import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


def normalize_isbn(value):
    return "".join(character for character in value.upper() if character not in "- \t")


def validate_isbn(value):
    isbn = normalize_isbn(value)
    if len(isbn) == 10:
        if not isbn[:9].isdigit() or not (isbn[9].isdigit() or isbn[9] == "X"):
            raise ValidationError("Introduce un ISBN-10 válido.", code="invalid_isbn")
        checksum = sum(int(digit) * (10 - index) for index, digit in enumerate(isbn[:9]))
        checksum += 10 if isbn[9] == "X" else int(isbn[9])
        if checksum % 11:
            raise ValidationError("El ISBN-10 no supera la comprobación.", code="invalid_isbn")
        return

    if len(isbn) == 13 and isbn.isdigit():
        checksum = sum(
            int(digit) * (1 if index % 2 == 0 else 3)
            for index, digit in enumerate(isbn[:12])
        )
        if (10 - checksum % 10) % 10 != int(isbn[12]):
            raise ValidationError("El ISBN-13 no supera la comprobación.", code="invalid_isbn")
        return

    raise ValidationError("Introduce un ISBN-10 o ISBN-13 válido.", code="invalid_isbn")


def book_cover_upload_path(instance, filename):
    safe_filename = os.path.basename(filename.replace("\\", "/"))
    return f"covers/{instance.owner_id}/{safe_filename}"


def validate_cover_size(image):
    if image.size > 5 * 1024 * 1024:
        raise ValidationError("La cubierta no puede superar los 5 MB.", code="cover_too_large")


class Genre(models.Model):
    name = models.CharField("género", max_length=80, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "género"
        verbose_name_plural = "géneros"

    def __str__(self):
        return self.name


class Libro(models.Model):
    class ReadingStatus(models.TextChoices):
        TO_READ = "to_read", "Por leer"
        READING = "reading", "Leyendo"
        READ = "read", "Leído"

    titulo = models.CharField("título", max_length=200)
    autor = models.CharField("autor", max_length=100)
    descripcion = models.TextField("descripción", blank=True)
    fecha_publicacion = models.DateField("fecha de publicación")
    isbn = models.CharField("ISBN", max_length=17, unique=True, validators=[validate_isbn])
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="books",
        null=True,
        blank=True,
    )
    genre = models.ForeignKey(
        Genre,
        on_delete=models.SET_NULL,
        related_name="books",
        null=True,
        blank=True,
        verbose_name="género",
    )
    tags = models.ManyToManyField(
        "BookTag",
        related_name="books",
        blank=True,
        verbose_name="etiquetas personales",
    )
    status = models.CharField(
        "estantería",
        max_length=12,
        choices=ReadingStatus.choices,
        default=ReadingStatus.TO_READ,
    )
    read_at = models.DateField("fecha de finalización", null=True, blank=True, editable=False)
    rating = models.PositiveSmallIntegerField(
        "valoración personal",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    review = models.TextField("reseña personal", blank=True)
    cover = models.ImageField(
        "cubierta",
        upload_to=book_cover_upload_path,
        blank=True,
        validators=[validate_cover_size],
    )
    created_at = models.DateTimeField("añadido", default=timezone.now, editable=False)
    updated_at = models.DateTimeField("actualizado", default=timezone.now, editable=False)

    class Meta:
        ordering = ["-updated_at", "titulo"]
        verbose_name = "libro"
        verbose_name_plural = "libros"
        constraints = [
            models.CheckConstraint(
                condition=Q(rating__isnull=True) | (Q(rating__gte=1) & Q(rating__lte=5)),
                name="libro_rating_between_1_and_5",
            )
        ]

    def clean(self):
        super().clean()
        if self.isbn:
            self.isbn = normalize_isbn(self.isbn)

    def save(self, *args, **kwargs):
        self.isbn = normalize_isbn(self.isbn)
        validate_isbn(self.isbn)
        previous_status = None
        if self.pk:
            previous_status = type(self).objects.filter(pk=self.pk).values_list(
                "status", flat=True
            ).first()
        if self.status == self.ReadingStatus.READ:
            if previous_status != self.ReadingStatus.READ or self.read_at is None:
                self.read_at = timezone.localdate()
        else:
            self.read_at = None
        self.updated_at = timezone.now()
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"updated_at", "read_at"}
        super().save(*args, **kwargs)

    def __str__(self):
        return self.titulo


class ReadingGoal(models.Model):
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reading_goal",
    )
    target_books = models.PositiveIntegerField(
        "libros que quieres leer este año",
        default=12,
        validators=[MinValueValidator(1)],
    )
    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        verbose_name = "objetivo de lectura"
        verbose_name_plural = "objetivos de lectura"
        constraints = [
            models.CheckConstraint(
                condition=Q(target_books__gte=1),
                name="reading_goal_target_positive",
            )
        ]

    def __str__(self):
        return f"{self.owner}: {self.target_books} libros"


class BookTag(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="book_tags",
    )
    name = models.CharField("nombre de etiqueta", max_length=40)
    created_at = models.DateTimeField("creada", auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "etiqueta personal"
        verbose_name_plural = "etiquetas personales"
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="unique_book_tag_per_owner")
        ]

    def clean(self):
        super().clean()
        self.name = " ".join(self.name.split())
        if self.owner_id and self.name:
            duplicates = type(self).objects.filter(owner_id=self.owner_id, name__iexact=self.name)
            if self.pk:
                duplicates = duplicates.exclude(pk=self.pk)
            if duplicates.exists():
                raise ValidationError({"name": "Ya tienes una etiqueta con ese nombre."})

    def __str__(self):
        return self.name


class ReadingList(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reading_lists",
    )
    name = models.CharField("nombre de la lista", max_length=80)
    description = models.TextField("descripción", blank=True)
    books = models.ManyToManyField(Libro, related_name="reading_lists", blank=True)
    created_at = models.DateTimeField("creada", auto_now_add=True)
    updated_at = models.DateTimeField("actualizada", auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "lista de lectura"
        verbose_name_plural = "listas de lectura"
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name"],
                name="unique_reading_list_name_per_owner",
            )
        ]

    def clean(self):
        super().clean()
        self.name = " ".join(self.name.split())

    def __str__(self):
        return self.name


class BookNote(models.Model):
    class Kind(models.TextChoices):
        NOTE = "note", "Nota"
        QUOTE = "quote", "Cita"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="book_notes",
    )
    book = models.ForeignKey(Libro, on_delete=models.CASCADE, related_name="personal_notes")
    kind = models.CharField("tipo", max_length=8, choices=Kind.choices, default=Kind.NOTE)
    body = models.TextField("texto")
    location = models.CharField("página o ubicación", max_length=80, blank=True)
    created_at = models.DateTimeField("creada", auto_now_add=True)
    updated_at = models.DateTimeField("actualizada", auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]
        verbose_name = "nota personal"
        verbose_name_plural = "notas personales"
        indexes = [models.Index(fields=["owner", "book"])]

    def clean(self):
        super().clean()
        if self.book_id and self.owner_id and not Libro.objects.filter(
            pk=self.book_id, owner_id=self.owner_id
        ).exists():
            raise ValidationError({"book": "Solo puedes añadir notas a tus propios libros."})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_kind_display()}: {self.book}"
