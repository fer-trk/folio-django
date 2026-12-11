from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import BookNote, BookTag, Genre, Libro, ReadingGoal, ReadingList, normalize_isbn, validate_isbn


def _set_accessible_field_attributes(form):
    errors = form.errors
    for name, field in form.fields.items():
        described_by = []
        if field.help_text:
            described_by.append(f"help-{name}")
        if errors.get(name):
            described_by.append(f"error-{name}")
            field.widget.attrs["aria-invalid"] = "true"
        if described_by:
            field.widget.attrs["aria-describedby"] = " ".join(described_by)


class BookForm(forms.ModelForm):
    class Meta:
        model = Libro
        fields = [
            "titulo",
            "autor",
            "genre",
            "fecha_publicacion",
            "isbn",
            "status",
            "rating",
            "review",
            "descripcion",
            "cover",
            "tags",
        ]
        widgets = {
            "titulo": forms.TextInput(attrs={"placeholder": "El nombre que no olvidas"}),
            "autor": forms.TextInput(attrs={"placeholder": "Nombre de quien lo escribió"}),
            "fecha_publicacion": forms.DateInput(attrs={"type": "date"}),
            "isbn": forms.TextInput(attrs={"placeholder": "9780306406157", "inputmode": "numeric"}),
            "review": forms.Textarea(attrs={"rows": 3, "placeholder": "Tus notas, sin spoilers..."}),
            "descripcion": forms.Textarea(attrs={"rows": 4, "placeholder": "¿De qué va este libro?"}),
            "cover": forms.ClearableFileInput(attrs={"accept": "image/*"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is None:
            user = getattr(self.instance, "owner", None)
        self.fields["tags"].queryset = (
            BookTag.objects.filter(owner=user).order_by("name")
            if user is not None and user.is_authenticated
            else BookTag.objects.none()
        )
        self.fields["tags"].help_text = "Elige etiquetas que hayas creado para tu biblioteca."
        self.fields["genre"].queryset = Genre.objects.order_by("name")
        self.fields["genre"].required = False
        self.fields["rating"].required = False
        self.fields["rating"].widget = forms.Select(
            choices=[("", "Sin valoración"), (1, "1 / 5"), (2, "2 / 5"), (3, "3 / 5"), (4, "4 / 5"), (5, "5 / 5")]
        )
        self.fields["descripcion"].required = False
        self.fields["review"].help_text = "Una opinión privada para tu biblioteca."
        self.fields["status"].help_text = "Mueve el libro entre tus estanterías."
        _set_accessible_field_attributes(self)

    def clean_isbn(self):
        isbn = normalize_isbn(self.cleaned_data["isbn"])
        validate_isbn(isbn)
        return isbn


class ReadingGoalForm(forms.ModelForm):
    class Meta:
        model = ReadingGoal
        fields = ["target_books"]
        widgets = {
            "target_books": forms.NumberInput(attrs={"min": "1", "step": "1", "inputmode": "numeric"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["target_books"].help_text = "El objetivo cuenta los libros que marques como leídos durante este año."
        _set_accessible_field_attributes(self)


class BookNoteForm(forms.ModelForm):
    class Meta:
        model = BookNote
        fields = ["kind", "body", "location"]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 5, "placeholder": "Escribe aquí tu nota o cita..."}),
            "location": forms.TextInput(attrs={"placeholder": "Por ejemplo, capítulo 3 o página 42"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["location"].required = False
        self.fields["location"].help_text = "Opcional. No añadas un número de página si no lo recuerdas."
        _set_accessible_field_attributes(self)


class ReadingListForm(forms.ModelForm):
    class Meta:
        model = ReadingList
        fields = ["name", "description", "books"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3, "placeholder": "¿Qué reúne esta lista?"}),
            "books": forms.SelectMultiple(attrs={"size": "8"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["books"].queryset = (
            Libro.objects.filter(owner=user).order_by("titulo")
            if user is not None
            else Libro.objects.none()
        )
        self.fields["books"].required = False
        self.fields["books"].help_text = "Puedes seleccionar varios libros. Solo aparecen los de tu biblioteca."
        _set_accessible_field_attributes(self)

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        duplicates = ReadingList.objects.filter(owner=self.user, name__iexact=name)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError("Ya tienes una lista con ese nombre.")
        return name


class BookTagForm(forms.ModelForm):
    class Meta:
        model = BookTag
        fields = ["name"]
        widgets = {"name": forms.TextInput(attrs={"placeholder": "Por ejemplo, para releer"})}

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner
        if owner is not None:
            self.instance.owner = owner
        _set_accessible_field_attributes(self)

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        duplicates = BookTag.objects.filter(owner=self.owner, name__iexact=name)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError("Ya tienes una etiqueta con ese nombre.")
        return name


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            {"autocomplete": "username", "autocapitalize": "none", "spellcheck": "false"}
        )
        self.fields["password"].widget.attrs["autocomplete"] = "current-password"
        _set_accessible_field_attributes(self)


class SignupForm(UserCreationForm):
    email = forms.EmailField(label="Correo electrónico")

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            {"autocomplete": "username", "autocapitalize": "none", "spellcheck": "false"}
        )
        self.fields["email"].widget.attrs["autocomplete"] = "email"
        self.fields["password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["password2"].widget.attrs["autocomplete"] = "new-password"
        self.fields["username"].help_text = "Este nombre aparecerá en tu saludo personal."
        _set_accessible_field_attributes(self)

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if self._meta.model.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Ya existe una cuenta con este correo electrónico.")
        return email
