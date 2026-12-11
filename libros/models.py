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
    status = models.CharField(
        "estantería",
        max_length=12,
        choices=ReadingStatus.choices,
        default=ReadingStatus.TO_READ,
    )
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
        self.updated_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.titulo
