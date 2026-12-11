from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import BookForm, SignupForm
from .models import Genre, Libro


def inicio(request):
    if request.user.is_authenticated:
        return redirect("lista_libros")
    return render(request, "libros/landing.html")


@login_required
def lista_libros(request):
    libros = Libro.objects.filter(owner=request.user).select_related("genre")
    query = request.GET.get("q", "").strip()
    status = request.GET.get("shelf", "")
    genre_id = request.GET.get("genre", "")

    if query:
        libros = libros.filter(
            Q(titulo__icontains=query)
            | Q(autor__icontains=query)
            | Q(isbn__icontains=query)
            | Q(genre__name__icontains=query)
        )
    if status in Libro.ReadingStatus.values:
        libros = libros.filter(status=status)
    if genre_id.isdigit():
        libros = libros.filter(genre_id=genre_id)

    paginator = Paginator(libros, 9)
    page_obj = paginator.get_page(request.GET.get("page"))
    query_params = request.GET.copy()
    query_params.pop("page", None)
    stats = Libro.objects.filter(owner=request.user).aggregate(
        total=Count("pk"),
        to_read=Count("pk", filter=Q(status=Libro.ReadingStatus.TO_READ)),
        reading=Count("pk", filter=Q(status=Libro.ReadingStatus.READING)),
        read=Count("pk", filter=Q(status=Libro.ReadingStatus.READ)),
    )
    return render(
        request,
        "libros/lista_libros.html",
        {
            "libros": page_obj,
            "page_obj": page_obj,
            "query": query,
            "selected_status": status,
            "selected_genre": genre_id,
            "genres": Genre.objects.all(),
            "stats": stats,
            "query_string": query_params.urlencode(),
        },
    )


@login_required
def detalle_libro(request, libro_id):
    libro = get_object_or_404(
        Libro.objects.select_related("genre"), pk=libro_id, owner=request.user
    )
    return render(request, "libros/detalle_libro.html", {"libro": libro})


@login_required
def crear_libro(request):
    if request.method == "POST":
        form = BookForm(request.POST, request.FILES)
        if form.is_valid():
            libro = form.save(commit=False)
            libro.owner = request.user
            libro.save()
            messages.success(request, "Libro añadido a tu biblioteca.")
            return redirect("detalle_libro", libro_id=libro.pk)
    else:
        form = BookForm()
    return render(request, "libros/formulario_libro.html", {"form": form, "is_new": True})


@login_required
def editar_libro(request, libro_id):
    libro = get_object_or_404(Libro, pk=libro_id, owner=request.user)
    if request.method == "POST":
        form = BookForm(request.POST, request.FILES, instance=libro)
        if form.is_valid():
            form.save()
            messages.success(request, "Cambios guardados.")
            return redirect("detalle_libro", libro_id=libro.pk)
    else:
        form = BookForm(instance=libro)
    return render(
        request,
        "libros/formulario_libro.html",
        {"form": form, "libro": libro, "is_new": False},
    )


@login_required
def eliminar_libro(request, libro_id):
    libro = get_object_or_404(Libro, pk=libro_id, owner=request.user)
    if request.method == "POST":
        libro.delete()
        messages.success(request, "Libro retirado de tu biblioteca.")
        return redirect("lista_libros")
    return render(request, "libros/eliminar_libro.html", {"libro": libro})


def registro(request):
    if request.user.is_authenticated:
        return redirect("lista_libros")
    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Tu espacio lector ya está listo.")
            return redirect("lista_libros")
    else:
        form = SignupForm()
    return render(request, "registration/signup.html", {"form": form})
