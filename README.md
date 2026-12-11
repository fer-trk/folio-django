# Folio — biblioteca personal de lectura

[![Django checks](https://github.com/fer-trk/folio-django/actions/workflows/django.yml/badge.svg)](https://github.com/fer-trk/folio-django/actions/workflows/django.yml)

Folio es una aplicación web Django para organizar una biblioteca privada: guardar libros, seguir su estado de lectura, escribir notas y citas, y construir listas propias. La interfaz en español combina una dirección visual editorial con navegación por teclado, contraste revisado y formularios accesibles.

Repositorio: <https://github.com/fer-trk/folio-django>

> **Alcance:** Folio es una base funcional para un proyecto de portafolio, no un servicio desplegado ni una declaración de conformidad legal. Las comprobaciones automatizadas no sustituyen una auditoría completa de accesibilidad, seguridad o privacidad en el entorno de producción.

## Contenido

- [Funciones](#funciones)
- [Arquitectura y modelo de datos](#arquitectura-y-modelo-de-datos)
- [Autenticación, propiedad y privacidad](#autenticación-propiedad-y-privacidad)
- [Accesibilidad y alcance legal](#accesibilidad-y-alcance-legal)
- [Tecnologías y requisitos](#tecnologías-y-requisitos)
- [Instalación local](#instalación-local)
- [Configuración](#configuración)
- [Datos, migraciones y archivos](#datos-migraciones-y-archivos)
- [Rutas principales](#rutas-principales)
- [Pruebas y CI](#pruebas-y-ci)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Solución de problemas](#solución-de-problemas)
- [Roadmap y límites actuales](#roadmap-y-límites-actuales)

## Funciones

### Catálogo personal

- Crear, consultar, editar y retirar libros de la biblioteca de la cuenta autenticada.
- Organizar libros en las estanterías **Por leer**, **Leyendo** y **Leídos**.
- Buscar por título, autor, ISBN o género; combinar búsqueda con filtros de estantería y género.
- Navegar resultados paginados, con nueve libros por página.
- Guardar género, valoración de 1 a 5, reseña personal y cubierta.

### Objetivos y estadísticas

- Cada cuenta tiene un objetivo anual de lectura, con valor inicial de 12 libros y un mínimo de 1.
- El progreso anual cuenta los libros actualmente en estado **Leído** cuya fecha de finalización pertenece al año local actual (`Europe/Madrid`).
- El panel muestra libros leídos este año, libros leídos en total, géneros distintos explorados y valoración media cuando existen valoraciones.
- Al cambiar un libro a **Leído**, Folio registra la fecha local. Al moverlo a otro estado, esa fecha se limpia; no se conserva un historial de cada relectura.

### Sugerencias locales

La biblioteca propone hasta tres títulos pendientes de la propia cuenta. Prioriza los géneros más frecuentes entre los libros **Leídos** o **Leyendo** y explica el motivo de cada sugerencia. Si no hay historial de géneros, muestra lecturas pendientes de la colección. El cálculo es local: no usa una API ni envía datos a servicios de recomendación.

### Notas, citas, listas y etiquetas

- Añadir a cada libro notas personales o citas, con página o ubicación opcional.
- Crear listas privadas con nombre, descripción y libros seleccionados de la propia biblioteca.
- Crear etiquetas personales y asignarlas a libros desde el formulario de edición.
- Eliminar una etiqueta la desvincula de los libros; eliminar una lista no elimina sus libros.

### Cubiertas y metadatos

- Subir cubiertas de imagen de hasta 5 MB.
- Validar ISBN-10 e ISBN-13 mediante checksum, normalizar guiones y espacios, y exigir que el ISBN sea único en toda la base de datos.
- El catálogo inicial de géneros incluye Ficción, No ficción, Fantasía, Misterio, Ciencia ficción y Ensayo. Se pueden administrar desde Django Admin.

## Arquitectura y modelo de datos

La aplicación sigue el patrón MVT de Django. La cuenta de usuario utiliza el modelo de autenticación estándar de Django; no hay un modelo de usuario personalizado.

| Modelo | Datos y relaciones |
| --- | --- |
| `Genre` | Catálogo de géneros compartido. |
| `Libro` | Metadatos bibliográficos, propietario, género, estantería, valoración, reseña, cubierta y fecha de finalización. |
| `ReadingGoal` | Objetivo anual individual; relación uno a uno con el usuario. |
| `BookNote` | Nota o cita asociada a un libro y a su propietario; ubicación opcional. |
| `ReadingList` | Lista individual con libros seleccionados mediante una relación muchos a muchos. |
| `BookTag` | Etiqueta individual, asociable a varios libros. |

`libros/models.py` contiene las entidades y reglas de dominio; `forms.py` limita las opciones de etiquetas y libros a los del usuario que envía el formulario; `views.py` aplica autenticación, filtrado por propietario y flujos CRUD. Las URL de la aplicación se incluyen bajo `/biblioteca/`.

Las vistas restringen sus consultas al usuario autenticado antes de mostrar o modificar libros, notas, listas y etiquetas. Los formularios de listas no aceptan IDs de libros de otras cuentas, y las notas comprueban que el libro pertenezca a su propietario. La relación entre etiqueta y libro se limita a etiquetas disponibles en el formulario de esa cuenta. Estas protecciones de la interfaz no equivalen a una política de acceso para cada fichero servido por un almacenamiento externo.

## Autenticación, propiedad y privacidad

- Registro, inicio y cierre de sesión usan formularios y vistas de Django. Los formularios de contraseña aplican los validadores configurados por Django; el registro no incluye verificación de correo.
- Las vistas privadas requieren sesión. Un libro de otra cuenta se trata como no encontrado en las operaciones de detalle y edición.
- Cada nota y cita se filtra por propietario y libro. Las reseñas de libro también se muestran dentro de la biblioteca propietaria.
- Los POST incluyen protección CSRF. Django escapa el contenido de plantillas por defecto.
- El campo `Libro.owner` admite `NULL` únicamente para conservar registros históricos cuando una migración no puede atribuirlos con seguridad. Las vistas normales no muestran registros sin propietario.
- El ISBN es único globalmente, no por usuario: dos cuentas no pueden registrar el mismo valor ISBN en la misma base de datos.

Las cubiertas se guardan bajo `media/covers/<id-de-cuenta>/`; esa ruta organiza los archivos, pero **no es por sí sola un control de autorización**. En desarrollo Django las sirve cuando `DEBUG` está activo. Para una instalación pública que requiera que las cubiertas sean privadas, hay que configurar almacenamiento y entrega con control de acceso; este repositorio no implementa una capa privada de media.

## Accesibilidad y alcance legal

La interfaz se diseña con **WCAG 2.2 AA como objetivo**, sin afirmar conformidad certificada. El trabajo implementado incluye idioma de documento, regiones semánticas, enlace para saltar al contenido, jerarquía de encabezados, foco visible, controles etiquetados, errores asociados a campos y resumen enfocable, nombres accesibles para acciones, estados distinguibles, objetivos táctiles de al menos 44 px en controles clave, reflujo responsive, preferencia de movimiento reducido y estilos para `forced-colors`.

Los tests comprueban estructura de páginas renderizadas, nombres y etiquetas de controles, referencias de error, algunos ratios de contraste y flujos de formularios. No sustituyen pruebas manuales con teclado, lectores de pantalla y ampliación, pruebas representativas con personas usuarias ni una revisión de cada criterio de WCAG/EN 301 549.

La aplicabilidad legal depende del proveedor y del servicio. El Real Decreto 1112/2018 se refiere al sector público; la Ley 11/2023 cubre determinados productos y servicios y contempla condiciones y excepciones. El proyecto no determina si una futura oferta queda dentro de esos ámbitos, no ofrece asesoramiento legal y no publica una declaración de accesibilidad.

Referencias oficiales:

- [Real Decreto 1112/2018 (BOE)](https://www.boe.es/buscar/doc.php?id=BOE-A-2018-12699)
- [Ley 11/2023 (BOE)](https://www.boe.es/buscar/doc.php?id=BOE-A-2023-11022)
- [EN 301 549 V3.2.1 en la decisión europea de normas armonizadas](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02018D2048-20210812)
- [WCAG 2.2 (W3C)](https://www.w3.org/TR/WCAG22/)

## Tecnologías y requisitos

- Python compatible con Django 5.2; el workflow de CI ejecuta Python 3.12.
- Django **5.2.20**.
- Pillow **12.3.0** para procesar imágenes de cubiertas.
- `asgiref`, `sqlparse` y `tzdata`, también fijados en `requirements.txt`.
- SQLite por defecto; no se requiere Node.js, servicio de correo, API externa ni cuenta de terceros para ejecutar Folio localmente.

Las dependencias están fijadas en [`requirements.txt`](requirements.txt). No se incluyen dependencias de interfaz alojadas externamente.

## Instalación local

Clona el repositorio canónico:

```powershell
git clone https://github.com/fer-trk/folio-django.git
cd folio-django
```

En Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

En macOS o Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Abre <http://127.0.0.1:8000/> para crear una cuenta. Para administrar géneros y libros con Django Admin, crea una cuenta administradora:

```bash
python manage.py createsuperuser
```

La ruta antigua `/libros/` redirige a la biblioteca actual `/biblioteca/`. La base de datos se crea al ejecutar las migraciones; no se distribuyen cuentas ni datos de demo.

## Configuración

`.env.example` enumera las variables, pero **Django no carga ese archivo automáticamente**. Exporta las variables en el entorno del proceso o en el gestor de configuración de tu despliegue. No guardes secretos en Git.

| Variable | Comportamiento |
| --- | --- |
| `DJANGO_DEBUG` | Por defecto `true`. En `false` se activa la configuración de seguridad de producción. |
| `DJANGO_SECRET_KEY` | Obligatoria cuando `DJANGO_DEBUG=false`; en desarrollo se usa una clave local fija que no sirve para producción. |
| `DJANGO_ALLOWED_HOSTS` | Hosts permitidos separados por comas. Por defecto: `localhost,127.0.0.1`. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Orígenes CSRF separados por comas, con esquema, por ejemplo `https://biblioteca.example.com`. |
| `DATABASE_PATH` | Ruta opcional a una base SQLite distinta de `db.sqlite3`. |
| `MEDIA_ROOT` | Directorio de datos de las cubiertas; por defecto `media/`. Debe persistir en el entorno que despliegues. |

Con `DJANGO_DEBUG=false`, Folio activa redirección HTTPS, cookies seguras y HSTS (un año, incluyendo subdominios y preload). Configura una clave fuerte, hosts exactos y orígenes HTTPS antes de publicar. Si hay un proxy TLS delante de Django, revisa su configuración para que el esquema HTTPS se comunique correctamente. Ejecuta `python manage.py check --deploy` como comprobación adicional de despliegue; puede señalar configuraciones que dependen de la infraestructura.

SQLite y almacenamiento local son adecuados para desarrollo y demos con almacenamiento persistente. El repositorio no configura una base de datos gestionada, almacenamiento de medios, correo transaccional, proxy, servidor WSGI/ASGI ni despliegue público. Planifica esos componentes antes de ofrecer el servicio a terceros.

## Datos, migraciones y archivos

Aplica el esquema con:

```bash
python manage.py migrate
```

Antes de migrar una instalación con datos, haz copia de seguridad de `db.sqlite3` (o de la base configurada) y del directorio de medios. No borres la base existente como procedimiento de actualización.

Las migraciones relevantes:

- `0001_initial`: tabla bibliográfica original.
- `0002_library_features`: géneros iniciales, propietarios, cubiertas, estanterías, valoración y reseña. Si en ese momento existe exactamente una cuenta, asigna a esa cuenta los libros históricos sin propietario. Si hay más de una, conserva esos libros con `owner=NULL` para no atribuirlos a una persona incorrecta; las vistas no los muestran hasta que se asignen de forma deliberada.
- `0003_rating_constraint`: limita las valoraciones a 1–5 también en la base de datos.
- `0004_libro_read_at_booktag_libro_tags_readinggoal_and_more`: añade fecha de finalización, objetivos, etiquetas, listas y notas. Para libros que ya estaban en **Leído**, usa su última fecha de actualización como fecha inicial de finalización.

`db.sqlite3`, `media/`, `staticfiles/`, entornos virtuales y bytecode están ignorados por Git. En producción, conserva y respalda la base de datos y los medios de forma independiente al código. La ruta de medios incluye el ID del usuario, pero la entrega de cubiertas no incorpora autorización privada.

## Rutas principales

| Ruta | Uso |
| --- | --- |
| `/` | Portada; una persona autenticada continúa a su biblioteca. |
| `/accounts/login/`, `/accounts/signup/` | Inicio de sesión y registro. |
| `/accounts/logout/` | Cierre de sesión mediante POST. |
| `/biblioteca/` | Catálogo privado, búsqueda, filtros, paginación, estadísticas y sugerencias. |
| `/biblioteca/objetivo/` | Ajustes del objetivo anual. |
| `/biblioteca/listas/` | Listas personales; desde aquí se crean, editan y eliminan. |
| `/biblioteca/etiquetas/` | Crear y eliminar etiquetas personales. |
| `/biblioteca/<id>/` | Detalle de un libro propio, con notas/citas y etiquetas. |
| `/biblioteca/<id>/notas/...` | Crear, editar y eliminar notas o citas del libro propio. |
| `/admin/` | Administración estándar de Django; crea una cuenta con `createsuperuser`. |
| `/libros/` | Redirección de compatibilidad a `/biblioteca/`. |

## Pruebas y CI

Ejecuta localmente:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

La suite cubre validación ISBN y valoraciones, registros y sesiones, propiedad y permisos CRUD, aislamiento de notas/listas/etiquetas, objetivos y estadísticas, recomendaciones, cubiertas, estructura accesible de páginas y algunos contrastes. GitHub Actions, en [`.github/workflows/django.yml`](.github/workflows/django.yml), ejecuta `check`, verificación de migraciones y tests en Ubuntu con Python 3.12 para cada push y pull request.

## Estructura del proyecto

```text
.
├── .github/
│   └── workflows/django.yml       # CI: checks, migraciones y tests
├── libros/
│   ├── migrations/                # Esquema y migraciones de datos
│   ├── static/libros/
│   │   ├── css/folio.css          # Diseño responsive y accesible
│   │   └── js/folio.js            # Foco del resumen de errores
│   ├── templates/
│   │   ├── libros/                # Biblioteca y herramientas de lectura
│   │   └── registration/          # Acceso y registro
│   ├── admin.py                   # Libros y géneros en Django Admin
│   ├── forms.py                   # Validación y formularios
│   ├── models.py                  # Entidades y reglas de dominio
│   ├── tests.py                   # Pruebas funcionales y accesibilidad
│   ├── urls.py                    # Rutas de biblioteca
│   └── views.py                   # Consultas y flujos autenticados
├── sistema_libros/
│   ├── settings.py                # Configuración por entorno
│   └── urls.py                    # Rutas principales
├── .env.example                   # Nombres de variables; no se carga automáticamente
├── manage.py
└── requirements.txt               # Dependencias fijadas
```

## Demo y capturas

Para una demo representativa, crea una cuenta de prueba y añade libros con varios géneros y estados. Marca alguno como **Leído** para mostrar el objetivo y las estadísticas; añade libros pendientes de un género frecuente para ver las sugerencias; crea una lista, una etiqueta y una nota o cita. Captura la biblioteca y una ficha en escritorio y móvil. Usa siempre datos ficticios: no publiques nombres, correos, cubiertas privadas ni textos personales de cuentas reales.

## Solución de problemas

- **`ImproperlyConfigured: DJANGO_SECRET_KEY must be set`**: define `DJANGO_SECRET_KEY` para el proceso antes de ejecutar con `DJANGO_DEBUG=false`. No reutilices la clave local de desarrollo.
- **`DisallowedHost`**: añade el hostname exacto a `DJANGO_ALLOWED_HOSTS`, separado por comas.
- **Error CSRF al enviar un formulario**: define `DJANGO_CSRF_TRUSTED_ORIGINS` con el origen completo y su esquema (`https://...`) cuando la aplicación se sirva desde otro host.
- **No aparecen los géneros o las tablas**: ejecuta `python manage.py migrate` y confirma que `DATABASE_PATH` apunta a la base prevista.
- **Una biblioteca histórica aparece vacía**: si había más de una cuenta al aplicar `0002`, los libros sin propietario quedaron sin asignar a propósito. Revisa y asigna cada registro con criterio antes de exponerlo; no los vincules automáticamente a una cuenta elegida al azar.
- **Una cubierta no se muestra en producción**: Django solo sirve medios automáticamente durante desarrollo. Configura almacenamiento y entrega persistentes en el despliegue; protege el acceso si la privacidad de la imagen es un requisito.
- **Cambios de CSS no aparecen**: comprueba que estás cargando el checkout correcto y que el navegador no conserva una versión en caché. Para despliegues, configura el servicio de estáticos y ejecuta `python manage.py collectstatic` cuando corresponda.
- **Cambios del modelo no tienen migración**: ejecuta `python manage.py makemigrations`, revisa el archivo generado y aplica `python manage.py migrate`; no edites una base desplegada manualmente.

## Roadmap y límites actuales

- Completar una auditoría manual de teclado, lectores de pantalla, ampliación y reflujo a 320 px y hasta 400 %, además de pruebas con personas usuarias con discapacidad.
- Validar accesibilidad y seguridad en todas las rutas y estados con tecnologías de asistencia y herramientas automatizadas complementarias; los tests actuales no son una certificación.
- Diseñar almacenamiento y entrega privada de cubiertas si Folio se ofrece como servicio con expectativa de confidencialidad de los archivos.
- Evaluar una base de datos y almacenamiento persistente gestionados antes de operar varias instancias o manejar una biblioteca de producción.
- Considerar un historial de sesiones de lectura si se necesita contar relecturas independientemente del estado actual del libro.

No se ha desplegado ningún servicio ni integrado APIs de terceros. La aplicabilidad de obligaciones legales de accesibilidad debe determinarse para el proveedor y el servicio concretos; este README no declara que Folio cumpla íntegramente WCAG, EN 301 549 ni la legislación europea o española.
