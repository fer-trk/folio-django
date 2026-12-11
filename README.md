# Folio — biblioteca personal

Folio transforma el CRUD original de libros en un espacio de lectura personal: una colección privada para guardar títulos, ordenar lecturas y conservar notas propias. Está construido con Django y una interfaz editorial de alto contraste, adaptable a pantallas pequeñas y sin dependencias de diseño alojadas externamente.

## Qué incluye

- Registro e inicio de sesión con cuentas de Django.
- Libros privados por propietario: cada persona solo puede consultar, editar o retirar sus propios registros.
- Estanterías **Por leer**, **Leyendo** y **Leídos**, con recuentos personales.
- Géneros, búsqueda por título/autor/ISBN/género, filtros combinables y paginación.
- ISBN-10 e ISBN-13 validados por checksum, normalizados y únicos.
- Valoración personal de 1 a 5, reseña privada y cubiertas subidas como imágenes (máximo 5 MB).
- Administración de Django para géneros y soporte operativo.
- Migraciones que conservan las cuentas y libros existentes. Si la base antigua tiene exactamente una cuenta, esa cuenta recibe los libros históricos; si hay más de una, los libros sin propietario quedan preservados pero ocultos para proteger la privacidad.

## Requisitos

- Python 3.11, 3.12 o 3.13.
- Dependencias fijadas en [`requirements.txt`](requirements.txt): Django 5.2 LTS y Pillow.

## Puesta en marcha local

En Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

En macOS o Linux, crea y activa el entorno con `python3 -m venv .venv` y `source .venv/bin/activate`; después ejecuta los mismos comandos de instalación y Django.

Abre <http://127.0.0.1:8000/> para crear una cuenta. La biblioteca queda en `/biblioteca/`; `/libros/` conserva una redirección para la dirección antigua. Para administrar géneros desde `/admin/`, crea una cuenta administradora con `python manage.py createsuperuser`. La aplicación también incluye géneros iniciales.

Por defecto, Django crea `db.sqlite3` y guarda las cubiertas en `media/`. Ambos directorios son datos locales ignorados por Git. En este repositorio se identificó el proyecto de nivel superior como la entrada activa; su base de datos local se conserva en el checkout, pero ya no forma parte del control de versiones. La copia duplicada `crud_python/` y los bytecode generados se retiraron.

## Configuración

Consulta [`.env.example`](.env.example) para las variables disponibles. Django no carga archivos `.env` por sí solo: configura estas variables en el entorno de ejecución o en la plataforma de despliegue.

| Variable | Uso |
| --- | --- |
| `DJANGO_DEBUG` | `true` para desarrollo; usa `false` fuera del entorno local. |
| `DJANGO_SECRET_KEY` | Clave privada obligatoria cuando `DJANGO_DEBUG=false`. No la guardes en el repositorio. |
| `DJANGO_ALLOWED_HOSTS` | Hosts permitidos separados por comas. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Orígenes HTTPS de confianza separados por comas, por ejemplo `https://biblioteca.example.com`. |
| `DATABASE_PATH` | Ruta opcional a una base SQLite distinta de `db.sqlite3`. |
| `MEDIA_ROOT` | Directorio opcional y persistente para las cubiertas subidas. |

Con `DJANGO_DEBUG=false` se activan la redirección HTTPS, las cookies seguras y HSTS. Antes de publicar, define la clave y los hosts correctos, aplica migraciones y revisa `python manage.py check --deploy`. SQLite y `media/` son adecuados para desarrollo y una instancia pequeña con almacenamiento persistente; una instalación de producción con varias instancias debería usar una base de datos y almacenamiento de medios administrados. No se configura ni despliega ningún servicio externo.

## Demo y capturas

Para una demo clara, crea una cuenta y añade varios libros con géneros y estados distintos; incluye al menos una cubierta para mostrar el tratamiento de imágenes y una reseña para enseñar la ficha personal. Captura `/biblioteca/` en escritorio y móvil, además de una ficha de detalle. Usa datos de ejemplo y evita mostrar nombres, correos o reseñas reales. No se distribuye una base de datos con cuentas precargadas.

## Estructura y arquitectura

El proyecto sigue el patrón MVT de Django:

```text
manage.py                    Entrada de comandos Django
sistema_libros/              Configuración, rutas y puntos WSGI/ASGI
libros/models.py             Libro, género, ISBN y reglas de cubiertas
libros/forms.py              Formularios de libros y registro
libros/views.py              Catálogo, autenticación y operaciones CRUD
libros/templates/            Vistas compartidas, biblioteca y cuentas
libros/static/libros/css/    Sistema visual responsive
libros/migrations/           Esquema y migración de datos iniciales
```

Las vistas filtran los libros por la cuenta autenticada antes de leer o modificar sus registros. Los formularios validan entradas, las plantillas escapan contenido por defecto y Django protege los POST mediante CSRF. Las cubiertas se guardan bajo `media/covers/<id-de-cuenta>/`.

## Comprobaciones

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

El workflow de GitHub Actions ejecuta estas comprobaciones en cada push y pull request.
