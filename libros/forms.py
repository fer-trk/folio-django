from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import Genre, Libro, normalize_isbn, validate_isbn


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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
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
