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
from .models import Genre, Libro, validate_isbn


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
        protected_responses = (
            self.client.get(reverse("lista_libros")),
            self.client.get(reverse("detalle_libro", args=[book.pk])),
            self.client.get(reverse("crear_libro")),
            self.client.get(reverse("editar_libro", args=[book.pk])),
            self.client.get(reverse("eliminar_libro", args=[book.pk])),
        )
        for response in protected_responses:
            with self.subTest(path=response.request["PATH_INFO"]):
                self.assert_accessible_page_shell(response)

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

    def test_book_form_rejects_an_invalid_isbn(self):
        form = BookForm(
            self.valid_book_form_data(isbn="9780306406158"),
        )
        self.assertFalse(form.is_valid())
        self.assertIn("isbn", form.errors)
