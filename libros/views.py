import mimetypes

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .forms import BookForm, BookNoteForm, BookTagForm, ReadingGoalForm, ReadingListForm, SignupForm
from .models import BookNote, BookTag, Genre, Libro, ReadingGoal, ReadingList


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
    owned_books = Libro.objects.filter(owner=request.user)
    stats = owned_books.aggregate(
        total=Count("pk"),
        to_read=Count("pk", filter=Q(status=Libro.ReadingStatus.TO_READ)),
        reading=Count("pk", filter=Q(status=Libro.ReadingStatus.READING)),
        read=Count("pk", filter=Q(status=Libro.ReadingStatus.READ)),
        average_rating=Avg("rating"),
    )
    year = timezone.localdate().year
    stats["read_this_year"] = owned_books.filter(read_at__year=year).count()
    stats["genre_count"] = owned_books.exclude(genre__isnull=True).values("genre_id").distinct().count()
    goal, _ = ReadingGoal.objects.get_or_create(owner=request.user)
    goal_progress_books = min(stats["read_this_year"], goal.target_books)
    goal_progress = round(goal_progress_books * 100 / goal.target_books)
    recommendations = _recommend_books(request.user)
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
            "goal": goal,
            "goal_progress": goal_progress,
            "goal_progress_books": goal_progress_books,
            "goal_remaining": max(0, goal.target_books - stats["read_this_year"]),
            "year": year,
            "recommendations": recommendations,
        },
    )


@login_required
@require_GET
def cover_image(request, owner_id, filename):
    if owner_id != request.user.pk:
        raise Http404

    cover_name = f"covers/{owner_id}/{filename}"
    if not Libro.objects.filter(owner=request.user, cover=cover_name).exists():
        raise Http404

    storage = Libro._meta.get_field("cover").storage
    try:
        image = storage.open(cover_name, "rb")
    except FileNotFoundError as error:
        raise Http404 from error
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    response = FileResponse(image, content_type=content_type)
    response["Cache-Control"] = "private, no-store"
    return response


def _recommend_books(user):
    owned_books = Libro.objects.filter(owner=user)
    favorite_genres = list(
        owned_books.filter(status__in=[Libro.ReadingStatus.READING, Libro.ReadingStatus.READ])
        .exclude(genre__isnull=True)
        .values("genre_id", "genre__name")
        .annotate(book_count=Count("pk"))
        .order_by("-book_count", "genre__name")[:3]
    )
    genre_rank = {genre["genre_id"]: position for position, genre in enumerate(favorite_genres)}
    candidates = list(
        owned_books.filter(status=Libro.ReadingStatus.TO_READ)
        .select_related("genre")
        .order_by("-updated_at", "titulo")
    )
    candidates.sort(key=lambda book: (genre_rank.get(book.genre_id, len(genre_rank)), book.titulo.casefold()))
    recommendations = []
    for book in candidates[:3]:
        if book.genre_id in genre_rank:
            reason = f"Porque ya disfrutas del género {book.genre.name}."
        else:
            reason = "Una lectura pendiente de tu biblioteca."
        recommendations.append({"book": book, "reason": reason})
    return recommendations


@login_required
def detalle_libro(request, libro_id):
    libro = get_object_or_404(
        Libro.objects.select_related("genre").prefetch_related("tags"),
        pk=libro_id,
        owner=request.user,
    )
    notes = BookNote.objects.filter(book=libro, owner=request.user)
    return render(request, "libros/detalle_libro.html", {"libro": libro, "notes": notes})


@login_required
def crear_libro(request):
    if request.method == "POST":
        form = BookForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            libro = form.save(commit=False)
            libro.owner = request.user
            libro.save()
            form.save_m2m()
            messages.success(request, "Libro añadido a tu biblioteca.")
            return redirect("detalle_libro", libro_id=libro.pk)
    else:
        form = BookForm(user=request.user)
    return render(request, "libros/formulario_libro.html", {"form": form, "is_new": True})


@login_required
def editar_libro(request, libro_id):
    libro = get_object_or_404(Libro, pk=libro_id, owner=request.user)
    if request.method == "POST":
        form = BookForm(request.POST, request.FILES, instance=libro, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Cambios guardados.")
            return redirect("detalle_libro", libro_id=libro.pk)
    else:
        form = BookForm(instance=libro, user=request.user)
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


@login_required
def objetivo_lectura(request):
    goal, _ = ReadingGoal.objects.get_or_create(owner=request.user)
    if request.method == "POST":
        form = ReadingGoalForm(request.POST, instance=goal)
        if form.is_valid():
            form.save()
            messages.success(request, "Tu objetivo anual se ha actualizado.")
            return redirect("lista_libros")
    else:
        form = ReadingGoalForm(instance=goal)
    year = timezone.localdate().year
    completed = Libro.objects.filter(owner=request.user, read_at__year=year).count()
    return render(
        request,
        "libros/objetivo_lectura.html",
        {
            "form": form,
            "goal": goal,
            "year": year,
            "completed": completed,
            "remaining": max(0, goal.target_books - completed),
        },
    )


@login_required
def crear_nota(request, libro_id):
    libro = get_object_or_404(Libro, pk=libro_id, owner=request.user)
    if request.method == "POST":
        form = BookNoteForm(request.POST)
        form.instance.book = libro
        form.instance.owner = request.user
        if form.is_valid():
            note = form.save()
            messages.success(request, "Tu nota privada se ha guardado.")
            return redirect("detalle_libro", libro_id=note.book_id)
    else:
        form = BookNoteForm()
    return render(request, "libros/formulario_nota.html", {"form": form, "libro": libro, "is_new": True})


@login_required
def editar_nota(request, libro_id, nota_id):
    libro = get_object_or_404(Libro, pk=libro_id, owner=request.user)
    note = get_object_or_404(BookNote, pk=nota_id, book=libro, owner=request.user)
    if request.method == "POST":
        form = BookNoteForm(request.POST, instance=note)
        if form.is_valid():
            form.save()
            messages.success(request, "Tu nota privada se ha actualizado.")
            return redirect("detalle_libro", libro_id=libro.pk)
    else:
        form = BookNoteForm(instance=note)
    return render(request, "libros/formulario_nota.html", {"form": form, "libro": libro, "is_new": False})


@login_required
def eliminar_nota(request, libro_id, nota_id):
    libro = get_object_or_404(Libro, pk=libro_id, owner=request.user)
    note = get_object_or_404(BookNote, pk=nota_id, book=libro, owner=request.user)
    if request.method == "POST":
        note.delete()
        messages.success(request, "La nota se ha eliminado.")
        return redirect("detalle_libro", libro_id=libro.pk)
    return render(request, "libros/eliminar_nota.html", {"libro": libro, "note": note})


@login_required
def listas_lectura(request):
    lists = (
        ReadingList.objects.filter(owner=request.user)
        .annotate(book_count=Count("books"))
        .order_by("name")
    )
    return render(request, "libros/listas_lectura.html", {"reading_lists": lists})


@login_required
def crear_lista(request):
    if request.method == "POST":
        form = ReadingListForm(request.POST, user=request.user)
        form.instance.owner = request.user
        if form.is_valid():
            reading_list = form.save()
            messages.success(request, "Tu lista personal está lista.")
            return redirect("editar_lista", lista_id=reading_list.pk)
    else:
        form = ReadingListForm(user=request.user)
    return render(request, "libros/formulario_lista.html", {"form": form, "is_new": True})


@login_required
def editar_lista(request, lista_id):
    reading_list = get_object_or_404(ReadingList, pk=lista_id, owner=request.user)
    if request.method == "POST":
        form = ReadingListForm(request.POST, instance=reading_list, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Tu lista se ha actualizado.")
            return redirect("editar_lista", lista_id=reading_list.pk)
    else:
        form = ReadingListForm(instance=reading_list, user=request.user)
    return render(
        request,
        "libros/formulario_lista.html",
        {"form": form, "reading_list": reading_list, "is_new": False},
    )


@login_required
def eliminar_lista(request, lista_id):
    reading_list = get_object_or_404(ReadingList, pk=lista_id, owner=request.user)
    if request.method == "POST":
        reading_list.delete()
        messages.success(request, "La lista se ha eliminado; tus libros siguen en la biblioteca.")
        return redirect("listas_lectura")
    return render(request, "libros/eliminar_lista.html", {"reading_list": reading_list})


@login_required
def gestionar_etiquetas(request):
    if request.method == "POST":
        form = BookTagForm(request.POST, owner=request.user)
        if form.is_valid():
            tag = form.save(commit=False)
            tag.owner = request.user
            tag.save()
            messages.success(request, "Etiqueta creada. Ya puedes asignarla a tus libros.")
            return redirect("gestionar_etiquetas")
    else:
        form = BookTagForm(owner=request.user)
    tags = BookTag.objects.filter(owner=request.user).annotate(book_count=Count("books"))
    return render(request, "libros/gestionar_etiquetas.html", {"form": form, "tags": tags})


@login_required
@require_POST
def eliminar_etiqueta(request, etiqueta_id):
    tag = get_object_or_404(BookTag, pk=etiqueta_id, owner=request.user)
    tag.delete()
    messages.success(request, "Etiqueta eliminada de tus libros.")
    return redirect("gestionar_etiquetas")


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
