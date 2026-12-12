from datetime import date
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .forms import BookForm
from .models import BookNote, BookTag, Genre, Libro, ReadingGoal, ReadingList, validate_isbn


FOLIO_CSS = Path(__file__).resolve().parent / "static" / "libros" / "css" / "folio.css"


def isbn13(number):
    prefix = f"978{number:09d}"
    checksum = sum(
        int(digit) * (1 if index % 2 == 0 else 3)
        for index, digit in enumerate(prefix)
    )
    return f"{prefix}{(10 - checksum % 10) % 10}"


def color_luminance(color):
    channels = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return sum(channel * weight for channel, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def contrast_ratio(first, second):
    lighter, darker = sorted((color_luminance(first), color_luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def css_declarations(css, selector):
    match = re.search(rf"{re.escape(selector)}\s*\{{([^}}]+)\}}", css)
    if not match:
        raise AssertionError(f"CSS selector is missing: {selector}")
    return dict(
        re.findall(r"(?:^|;)\s*(color|background)\s*:\s*(#[0-9a-fA-F]{6})", match.group(1))
    )


class AccessibilityDesignTests(SimpleTestCase):
    def test_core_text_and_focus_colors_meet_wcag_contrast_thresholds(self):
        css = FOLIO_CSS.read_text(encoding="utf-8")
        root = re.search(r":root\s*\{([^}]+)\}", css).group(1)
        tokens = dict(re.findall(r"(--[\w-]+)\s*:\s*(#[0-9a-fA-F]{6})", root))
        for text, surface in (
            ("--muted-on-paper", "--paper"),
            ("--muted-on-paper", "--paper-deep"),
            ("--muted-on-dark", "--night"),
            ("--muted-on-dark", "--night-raised"),
        ):
            with self.subTest(text=text, surface=surface):
                self.assertGreaterEqual(
                    contrast_ratio(tokens[text], tokens[surface]),
                    4.5,
                )
        for surface in ("--paper", "--paper-deep", "--lime"):
            with self.subTest(focus_surface=surface):
                self.assertGreaterEqual(
                    contrast_ratio(tokens["--focus-light"], tokens[surface]),
                    3,
                )
        for surface in ("#f5f2e9", "--paper-deep"):
            with self.subTest(control_surface=surface):
                background = tokens.get(surface, surface)
                self.assertGreaterEqual(
                    contrast_ratio(tokens["--control-border"], background),
                    3,
                )

    def test_cover_and_reading_status_text_meets_normal_text_contrast(self):
        css = FOLIO_CSS.read_text(encoding="utf-8")
        for selector in (
            ".cover-tone-1",
            ".cover-tone-2",
            ".cover-tone-3",
            ".cover-tone-4",
            ".cover-tone-5",
            ".cover-tone-6",
            ".shelf-reading",
            ".shelf-read",
            ".shelf-to_read",
        ):
            declarations = css_declarations(css, selector)
            with self.subTest(selector=selector):
                self.assertGreaterEqual(
                    contrast_ratio(declarations["color"], declarations["background"]),
                    4.5,
                )
        self.assertIn("@media (prefers-reduced-motion: reduce)", css)
        self.assertIn("@media (forced-colors: active)", css)

    def test_ephemeral_demo_notice_meets_normal_text_contrast(self):
        css = FOLIO_CSS.read_text(encoding="utf-8")
        declarations = css_declarations(css, ".demo-notice")
        self.assertGreaterEqual(
            contrast_ratio(declarations["color"], declarations["background"]),
            4.5,
        )


class AccessibilityMarkupParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = []
        self.labels = []
        self.controls = []
        self.links = []
        self.buttons = []
        self.images = []
        self.headings = []
        self.landmarks = []
        self.skip_link = False
        self.main = None
        self._active_links = []
        self._active_buttons = []
        self._in_title = False
        self.title = []
        self.language = None

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "html":
            self.language = attrs.get("lang")
        if tag == "title":
            self._in_title = True
        if attrs.get("id"):
            self.ids.append(attrs["id"])
        if tag == "label" and attrs.get("for"):
            self.labels.append(attrs["for"])
        if tag in {"input", "select", "textarea"} and attrs.get("type") != "hidden":
            self.controls.append(attrs)
        if tag == "a":
            self._active_links.append({"attrs": attrs, "text": []})
        if tag == "button":
            self._active_buttons.append({"attrs": attrs, "text": []})
        if tag == "img":
            self.images.append(attrs)
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.headings.append(tag)
        if tag == "nav":
            self.landmarks.append(attrs.get("aria-label") or attrs.get("aria-labelledby"))
        if tag == "main":
            self.main = attrs
        if tag == "a" and attrs.get("href") == "#contenido":
            self.skip_link = True

    def handle_data(self, data):
        if self._in_title:
            self.title.append(data)
        for link in self._active_links:
            link["text"].append(data)
        for button in self._active_buttons:
            button["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._active_links:
            self.links.append(self._active_links.pop())
        if tag == "button" and self._active_buttons:
            self.buttons.append(self._active_buttons.pop())
        if tag == "title":
            self._in_title = False


class ISBNValidationTests(TestCase):
    def test_accepts_isbn10_and_isbn13(self):
        validate_isbn("0-306-40615-2")
        validate_isbn("978-0-306-40615-7")

    def test_rejects_bad_checksum_and_invalid_characters(self):
        for value in ("9780306406158", "0306406153", "97803064A6157"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_isbn(value)

    def test_model_stores_normalized_isbn(self):
        book = Libro(
            titulo="La biblioteca de la medianoche",
            autor="Matt Haig",
            fecha_publicacion=date(2020, 8, 13),
            isbn="978-0-306-40615-7",
        )
        book.full_clean()
        book.save()
        self.assertEqual(book.isbn, "9780306406157")

    def test_duplicate_isbn_is_rejected_after_normalization(self):
        Libro.objects.create(
            titulo="Primero",
            autor="Autor",
            fecha_publicacion=date(2024, 1, 1),
            isbn="9780306406157",
        )
        duplicate = Libro(
            titulo="Duplicado",
            autor="Otra autora",
            fecha_publicacion=date(2024, 1, 1),
            isbn="978-0-306-40615-7",
        )
        with self.assertRaises(ValidationError):
            duplicate.full_clean()

    def test_rating_must_be_between_one_and_five(self):
        book = Libro(
            titulo="Lectura",
            autor="Autora",
            fecha_publicacion=date(2024, 1, 1),
            isbn=isbn13(90),
            rating=6,
        )
        with self.assertRaises(ValidationError):
            book.full_clean()


class LibraryFlowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.reader = user_model.objects.create_user(
            username="ines",
            email="ines@example.test",
            password="Folio-reader!2026",
        )
        self.other_reader = user_model.objects.create_user(
            username="leo",
            email="leo@example.test",
            password="Folio-reader!2026",
        )
        self.genre, _ = Genre.objects.get_or_create(name="Fantasía")

    def create_book(self, owner=None, **overrides):
        values = {
            "titulo": "Una historia para volver",
            "autor": "Irene Sol",
            "descripcion": "Un mundo hecho de memoria.",
            "fecha_publicacion": date(2024, 3, 10),
            "isbn": isbn13(Libro.objects.count() + 1),
            "owner": owner or self.reader,
            "genre": self.genre,
            "status": Libro.ReadingStatus.TO_READ,
        }
        values.update(overrides)
        return Libro.objects.create(**values)

    def valid_book_form_data(self, **overrides):
        data = {
            "titulo": "El jardín secreto",
            "autor": "Frances Hodgson Burnett",
            "genre": self.genre.pk,
            "fecha_publicacion": "1911-01-01",
            "isbn": "9780306406157",
            "status": Libro.ReadingStatus.READING,
            "rating": "5",
            "review": "Quiero volver a este jardín.",
            "descripcion": "Una historia de descubrimiento.",
        }
        data.update(overrides)
        return data

    def assert_accessible_page_shell(self, response):
        parser = AccessibilityMarkupParser()
        parser.feed(response.content.decode(response.charset))
        self.assertTrue(parser.skip_link, "Every page needs a skip-to-content link.")
        self.assertEqual(parser.language, "es")
        self.assertTrue("".join(parser.title).strip())
        self.assertIsNotNone(parser.main)
        self.assertEqual(parser.main.get("id"), "contenido")
        self.assertEqual(parser.main.get("tabindex"), "-1")
        self.assertEqual(parser.landmarks, ["Navegación principal"])
        self.assertEqual(parser.headings.count("h1"), 1)
        self.assertEqual(len(parser.ids), len(set(parser.ids)), "HTML IDs must be unique.")
        for link in parser.links:
            name = link["attrs"].get("aria-label", "").strip()
            name += "".join(link["text"]).strip()
            self.assertTrue(name, f"Link has no accessible name: {link['attrs']}")
        for button in parser.buttons:
            name = button["attrs"].get("aria-label", "").strip()
            name += "".join(button["text"]).strip()
            self.assertTrue(name, f"Button has no accessible name: {button['attrs']}")
        for image in parser.images:
            self.assertIn("alt", image, "Images need an alt attribute, including decorative images.")
        for control in parser.controls:
            control_id = control.get("id")
            named = control.get("aria-label") or control.get("aria-labelledby")
            self.assertTrue(control_id or named, f"Form control needs an ID or accessible name: {control}")
            self.assertTrue(
                named or control_id in parser.labels,
                f"Form control must have a programmatically associated label: {control}",
            )
            for description_id in control.get("aria-describedby", "").split():
                self.assertIn(description_id, parser.ids, f"Missing description target: {description_id}")

    def test_public_and_authenticated_pages_have_accessible_shells_and_names(self):
        public_responses = (
            self.client.get(reverse("inicio")),
            self.client.get(reverse("login")),
            self.client.get(reverse("registro")),
        )
        for response in public_responses:
            with self.subTest(path=response.request["PATH_INFO"]):
                self.assert_accessible_page_shell(response)

        self.client.force_login(self.reader)
        book = self.create_book()
        tag = BookTag.objects.create(owner=self.reader, name="Favoritos")
        book.tags.add(tag)
        reading_list = ReadingList.objects.create(owner=self.reader, name="Para releer")
        reading_list.books.add(book)
        note = BookNote.objects.create(
            owner=self.reader,
            book=book,
            kind=BookNote.Kind.QUOTE,
            body="Una cita accesible.",
        )
        protected_responses = (
            self.client.get(reverse("lista_libros")),
            self.client.get(reverse("detalle_libro", args=[book.pk])),
            self.client.get(reverse("crear_libro")),
            self.client.get(reverse("editar_libro", args=[book.pk])),
            self.client.get(reverse("eliminar_libro", args=[book.pk])),
            self.client.get(reverse("objetivo_lectura")),
            self.client.get(reverse("listas_lectura")),
            self.client.get(reverse("crear_lista")),
            self.client.get(reverse("editar_lista", args=[reading_list.pk])),
            self.client.get(reverse("eliminar_lista", args=[reading_list.pk])),
            self.client.get(reverse("gestionar_etiquetas")),
            self.client.get(reverse("crear_nota", args=[book.pk])),
            self.client.get(reverse("editar_nota", args=[book.pk, note.pk])),
            self.client.get(reverse("eliminar_nota", args=[book.pk, note.pk])),
        )
        for response in protected_responses:
            with self.subTest(path=response.request["PATH_INFO"]):
                self.assert_accessible_page_shell(response)

    def test_goal_progress_and_statistics_count_only_owned_books_completed_this_year(self):
        completed_book = self.create_book(status=Libro.ReadingStatus.READ, rating=4)
        other_book = self.create_book(
            owner=self.other_reader,
            status=Libro.ReadingStatus.READ,
            rating=5,
            isbn=isbn13(91),
        )
        self.client.force_login(self.reader)

        response = self.client.get(reverse("lista_libros"))
        self.assertEqual(response.context["stats"]["read_this_year"], 1)
        self.assertEqual(response.context["stats"]["read"], 1)
        self.assertEqual(response.context["stats"]["average_rating"], 4)
        self.assertEqual(response.context["goal"].target_books, 12)
        self.assertIsNotNone(completed_book.read_at)
        self.assertIsNotNone(other_book.read_at)

        response = self.client.post(reverse("objetivo_lectura"), {"target_books": "2"})
        self.assertRedirects(response, reverse("lista_libros"))
        goal = ReadingGoal.objects.get(owner=self.reader)
        self.assertEqual(goal.target_books, 2)

        response = self.client.post(reverse("objetivo_lectura"), {"target_books": "0"})
        self.assertEqual(response.status_code, 200)
        goal.refresh_from_db()
        self.assertEqual(goal.target_books, 2)

        completed_book.status = Libro.ReadingStatus.TO_READ
        completed_book.save()
        self.assertIsNone(completed_book.read_at)

    def test_recommendations_use_owned_books_and_favor_genres_in_reading_history(self):
        other_genre, _ = Genre.objects.get_or_create(name="Romance")
        self.create_book(status=Libro.ReadingStatus.READ, rating=5)
        preferred = self.create_book(titulo="La próxima aventura")
        other_pending = self.create_book(titulo="Un misterio pendiente", genre=other_genre)
        self.create_book(owner=self.other_reader, titulo="Libro ajeno", isbn=isbn13(92))
        self.client.force_login(self.reader)

        response = self.client.get(reverse("lista_libros"))
        recommendations = response.context["recommendations"]
        recommended_books = [item["book"] for item in recommendations]
        self.assertEqual(recommended_books[0], preferred)
        self.assertIn(other_pending, recommended_books)
        self.assertTrue(all(book.owner_id == self.reader.pk for book in recommended_books))
        self.assertTrue(
            all(book.status == Libro.ReadingStatus.TO_READ for book in recommended_books)
        )

    def test_private_book_notes_support_crud_and_reject_other_users(self):
        book = self.create_book()
        other_book = self.create_book(owner=self.other_reader, isbn=isbn13(93))
        invalid_note = BookNote(
            owner=self.reader,
            book=other_book,
            kind=BookNote.Kind.NOTE,
            body="No debe guardarse.",
        )
        with self.assertRaises(ValidationError):
            invalid_note.save()

        self.client.force_login(self.reader)
        response = self.client.post(
            reverse("crear_nota", args=[book.pk]),
            {"kind": BookNote.Kind.QUOTE, "body": "Una frase que quiero recordar.", "location": "p. 18"},
        )
        self.assertRedirects(response, reverse("detalle_libro", args=[book.pk]))
        note = BookNote.objects.get(book=book, owner=self.reader)
        self.assertContains(self.client.get(reverse("detalle_libro", args=[book.pk])), note.body)
        self.assertEqual(note.location, "p. 18")

        response = self.client.post(
            reverse("editar_nota", args=[book.pk, note.pk]),
            {"kind": BookNote.Kind.NOTE, "body": "Mi reflexión privada.", "location": ""},
        )
        self.assertRedirects(response, reverse("detalle_libro", args=[book.pk]))
        note.refresh_from_db()
        self.assertEqual(note.body, "Mi reflexión privada.")

        self.client.force_login(self.other_reader)
        self.assertEqual(self.client.get(reverse("editar_nota", args=[book.pk, note.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("eliminar_nota", args=[book.pk, note.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("crear_nota", args=[other_book.pk])).status_code, 200)

        self.client.force_login(self.reader)
        response = self.client.post(reverse("eliminar_nota", args=[book.pk, note.pk]))
        self.assertRedirects(response, reverse("detalle_libro", args=[book.pk]))
        self.assertFalse(BookNote.objects.filter(pk=note.pk).exists())

    def test_custom_tags_and_reading_lists_only_accept_the_owners_books(self):
        book = self.create_book(titulo="Un libro propio")
        other_book = self.create_book(owner=self.other_reader, isbn=isbn13(94))
        self.client.force_login(self.reader)

        response = self.client.post(reverse("gestionar_etiquetas"), {"name": "  Para releer  "})
        self.assertRedirects(response, reverse("gestionar_etiquetas"))
        tag = BookTag.objects.get(owner=self.reader, name="Para releer")
        other_tag = BookTag.objects.create(owner=self.other_reader, name="Privada")

        response = self.client.post(
            reverse("editar_libro", args=[book.pk]),
            self.valid_book_form_data(
                titulo=book.titulo,
                isbn=book.isbn,
                tags=[str(tag.pk)],
            ),
        )
        self.assertRedirects(response, reverse("detalle_libro", args=[book.pk]))
        book.refresh_from_db()
        self.assertEqual(list(book.tags.all()), [tag])

        response = self.client.post(
            reverse("editar_libro", args=[book.pk]),
            self.valid_book_form_data(
                titulo=book.titulo,
                isbn=book.isbn,
                tags=[str(other_tag.pk)],
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(book.tags.all()), [tag])

        response = self.client.post(
            reverse("crear_lista"),
            {"name": "Para el verano", "description": "Lecturas tranquilas", "books": [str(book.pk)]},
        )
        self.assertEqual(response.status_code, 302)
        reading_list = ReadingList.objects.get(owner=self.reader, name="Para el verano")
        self.assertEqual(list(reading_list.books.all()), [book])

        response = self.client.post(
            reverse("editar_lista", args=[reading_list.pk]),
            {"name": reading_list.name, "description": reading_list.description, "books": [str(other_book.pk)]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(reading_list.books.all()), [book])

        self.client.force_login(self.other_reader)
        self.assertEqual(self.client.get(reverse("editar_lista", args=[reading_list.pk])).status_code, 404)
        self.assertEqual(
            self.client.post(reverse("eliminar_etiqueta", args=[tag.pk])).status_code,
            404,
        )

        self.client.force_login(self.reader)
        response = self.client.post(reverse("eliminar_etiqueta", args=[tag.pk]))
        self.assertRedirects(response, reverse("gestionar_etiquetas"))
        self.assertFalse(BookTag.objects.filter(pk=tag.pk).exists())
        self.assertFalse(book.tags.filter(pk=tag.pk).exists())

        response = self.client.post(reverse("eliminar_lista", args=[reading_list.pk]))
        self.assertRedirects(response, reverse("listas_lectura"))
        self.assertFalse(ReadingList.objects.filter(pk=reading_list.pk).exists())
        self.assertTrue(Libro.objects.filter(pk=book.pk, owner=self.reader).exists())

    def test_invalid_book_submission_exposes_linked_errors_and_focus_target(self):
        self.client.force_login(self.reader)
        response = self.client.post(reverse("crear_libro"), {})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-error-summary')
        self.assertContains(response, 'href="#id_titulo"')
        self.assertContains(response, 'aria-invalid="true"')
        self.assertContains(response, 'aria-describedby="error-titulo"')
        self.assert_accessible_page_shell(response)

    def test_anonymous_visitors_are_sent_to_login(self):
        response = self.client.get(reverse("lista_libros"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('lista_libros')}",
        )

    def test_landing_page_and_login_are_available(self):
        self.assertEqual(self.client.get(reverse("inicio")).status_code, 200)
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)
        self.assertEqual(self.client.get(reverse("registro")).status_code, 200)
        response = self.client.post(
            reverse("login"),
            {"username": "ines", "password": "Folio-reader!2026"},
        )
        self.assertRedirects(response, reverse("lista_libros"))

    @override_settings(FOLIO_EPHEMERAL_DEMO=True)
    def test_ephemeral_demo_displays_a_data_loss_notice(self):
        response = self.client.get(reverse("inicio"))
        self.assertContains(response, "Demo gratuita y temporal.")
        self.assertContains(response, "Usa solo datos ficticios")
        self.assert_accessible_page_shell(response)

    def test_signed_out_navigation_has_distinct_auth_actions_and_one_landing_cta(self):
        response = self.client.get(reverse("inicio"))
        parser = AccessibilityMarkupParser()
        parser.feed(response.content.decode(response.charset))
        links = [
            ("".join(link["text"]).strip(), link["attrs"].get("href"))
            for link in parser.links
        ]

        self.assertIn(("Iniciar sesión", reverse("login")), links)
        self.assertIn(("Crear usuario ↗", reverse("registro")), links)
        signup_ctas = [href for text, href in links if text.startswith("Crear mi biblioteca")]
        self.assertEqual(signup_ctas, [reverse("registro")])

        signup_response = self.client.get(reverse("registro"))
        self.assertContains(signup_response, "<title>Crear cuenta — Folio</title>")
        self.assertContains(signup_response, ">Crear cuenta <span")
        self.assertNotContains(signup_response, "Crear mi biblioteca")

    def test_authenticated_navigation_keeps_library_and_account_actions(self):
        self.client.force_login(self.reader)
        response = self.client.get(reverse("lista_libros"))
        self.assertContains(response, f'href="{reverse("lista_libros")}"')
        self.assertContains(response, "Mi biblioteca")
        self.assertContains(response, "Añadir libro")
        self.assertContains(response, self.reader.username)
        self.assertContains(response, ">Salir</button>")

    def test_owner_can_render_book_detail_and_management_pages(self):
        book = self.create_book()
        self.client.force_login(self.reader)
        for url in (
            reverse("detalle_libro", args=[book.pk]),
            reverse("crear_libro"),
            reverse("editar_libro", args=[book.pk]),
            reverse("eliminar_libro", args=[book.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_signup_creates_and_authenticates_a_reader(self):
        response = self.client.post(
            reverse("registro"),
            {
                "username": "nora",
                "email": "nora@example.test",
                "password1": "A-longer-reader-pass-81!",
                "password2": "A-longer-reader-pass-81!",
            },
        )
        self.assertRedirects(response, reverse("lista_libros"))
        self.assertTrue(
            self.client.session.get("_auth_user_id"),
        )
        self.assertTrue(get_user_model().objects.filter(username="nora").exists())

    def test_reader_can_create_edit_and_delete_a_book(self):
        self.client.force_login(self.reader)
        response = self.client.post(
            reverse("crear_libro"),
            self.valid_book_form_data(),
        )
        self.assertEqual(response.status_code, 302)
        book = Libro.objects.get(titulo="El jardín secreto")
        self.assertEqual(book.owner, self.reader)
        self.assertEqual(book.status, Libro.ReadingStatus.READING)
        self.assertEqual(book.rating, 5)

        response = self.client.post(
            reverse("editar_libro", args=[book.pk]),
            self.valid_book_form_data(
                titulo="El jardín secreto, de nuevo",
                isbn=isbn13(54),
                status=Libro.ReadingStatus.READ,
                rating="4",
            ),
        )
        self.assertRedirects(response, reverse("detalle_libro", args=[book.pk]))
        book.refresh_from_db()
        self.assertEqual(book.titulo, "El jardín secreto, de nuevo")
        self.assertEqual(book.status, Libro.ReadingStatus.READ)

        response = self.client.post(reverse("eliminar_libro", args=[book.pk]))
        self.assertRedirects(response, reverse("lista_libros"))
        self.assertFalse(Libro.objects.filter(pk=book.pk).exists())

    def test_readers_cannot_view_or_change_another_readers_book(self):
        book = self.create_book(owner=self.reader)
        self.client.force_login(self.other_reader)
        for url in (
            reverse("detalle_libro", args=[book.pk]),
            reverse("editar_libro", args=[book.pk]),
            reverse("eliminar_libro", args=[book.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
        self.client.post(reverse("eliminar_libro", args=[book.pk]))
        self.assertTrue(Libro.objects.filter(pk=book.pk, owner=self.reader).exists())

    def test_search_shelf_and_genre_filters_are_applied_to_owned_books(self):
        matching = self.create_book(
            titulo="Cartografía de los sueños",
            status=Libro.ReadingStatus.READING,
        )
        self.create_book(
            owner=self.other_reader,
            titulo="Cartografía de otra persona",
            status=Libro.ReadingStatus.READING,
        )
        self.client.force_login(self.reader)
        response = self.client.get(
            reverse("lista_libros"),
            {"q": "Cartografía", "shelf": "reading", "genre": str(self.genre.pk)},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["libros"]), [matching])

    def test_library_paginates_nine_books_at_a_time(self):
        for number in range(10):
            self.create_book(titulo=f"Libro {number}")
        self.client.force_login(self.reader)
        first_page = self.client.get(reverse("lista_libros"))
        second_page = self.client.get(reverse("lista_libros"), {"page": 2})
        self.assertEqual(first_page.context["libros"].paginator.count, 10)
        self.assertEqual(len(first_page.context["libros"]), 9)
        self.assertEqual(len(second_page.context["libros"]), 1)

    def test_owner_can_upload_a_book_cover(self):
        image_bytes = BytesIO()
        Image.new("RGB", (4, 6), color=(70, 90, 60)).save(image_bytes, format="PNG")
        upload = SimpleUploadedFile("cover.png", image_bytes.getvalue(), content_type="image/png")
        self.client.force_login(self.reader)
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                data = self.valid_book_form_data(isbn=isbn13(87))
                data["cover"] = upload
                response = self.client.post(
                    reverse("crear_libro"),
                    data,
                )
                self.assertEqual(response.status_code, 302)
                book = Libro.objects.get(isbn=isbn13(87))
                self.assertTrue(book.cover.name.startswith(f"covers/{self.reader.pk}/"))
                self.assertTrue(book.cover.storage.exists(book.cover.name))

    def test_book_covers_are_only_served_to_their_owner(self):
        image_bytes = BytesIO()
        Image.new("RGB", (4, 6), color=(70, 90, 60)).save(image_bytes, format="PNG")
        image_content = image_bytes.getvalue()
        book = self.create_book()

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                book.cover.save(
                    "cover.png",
                    SimpleUploadedFile("cover.png", image_content, content_type="image/png"),
                    save=True,
                )
                url = book.cover.url

                self.client.force_login(self.reader)
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Content-Type"], "image/png")
                self.assertEqual(response["Cache-Control"], "private, no-store")
                self.assertEqual(b"".join(response.streaming_content), image_content)

                self.client.force_login(self.other_reader)
                self.assertEqual(self.client.get(url).status_code, 404)

                self.client.logout()
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_book_form_rejects_an_invalid_isbn(self):
        form = BookForm(
            self.valid_book_form_data(isbn="9780306406158"),
        )
        self.assertFalse(form.is_valid())
        self.assertIn("isbn", form.errors)
