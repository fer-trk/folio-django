# CRUD_con_Django

## 1. ¿Qué es un CRUD y cuál es su propósito en el desarrollo de aplicaciones web?

CRUD es un acrónimo de las cuatro operaciones básicas que suelen realizarse sobre una base de datos:

- Create: crear información.
- Read: leer o visualizar información.
- Update: modificar información existente.
- Delete: eliminar información.

Cada letra en CRUD tiene un método de petición HTTP (HTTP request) correspondiente.

- Create: POST
- Read: GET
- Update: PUT o PATCH
- Delete: DELETE

El objetivo de un CRUD es permitir que una aplicación pueda gestionar datos de manera completa. La mayoría de las aplicaciones web utilizan esta lógica, aunque muchas veces no lo notemos.
Por ejemplo, una aplicación como Spotify utiliza un CRUD cuando un usuario crea una playlist, visualiza canciones, modifica el nombre de la lista o elimina temas.

En este proyecto, el CRUD se aplica sobre una lista de libros:
- Crear un libro.
- Ver los libros registrados.
- Editar un libro.
- Eliminar un libro.


---

## 2. ¿Qué son los patrones de arquitectura en desarrollo de software?

Los patrones de arquitectura son formas organizadas y reutilizables de estructurar una aplicación. Ayudan a separar responsabilidades dentro del proyecto para que el código sea más claro, mantenible y escalable.

### ¿Qué es el patrón MVC?

MVC significa Modelo - Vista - Controlador.

- Modelo: administra los datos y la lógica de negocio.
- Vista: muestra la información al usuario.
- Controlador: recibe las acciones del usuario y conecta la vista con el modelo.

Este patrón busca separar la lógica interna de la interfaz visual.

### ¿Qué es el patrón MVT?

MVT significa Modelo - Vista - Template.

Es una adaptación de MVC utilizada por Django.

- Modelo: define la estructura de los datos y la interacción con la base de datos.
- Vista: contiene la lógica de la aplicación y procesa las solicitudes.
- Template: representa la parte visual en HTML.

### Diferencias entre MVC y MVT

La principal diferencia es que en Django gran parte del trabajo que normalmente haría el controlador ya viene integrado en el framework.
En MVC existe un controlador explícito, mientras que en MVT Django gestiona internamente gran parte de esa conexión.

Además:
- En MVC la vista suele contener lógica.
- En Django el template se utiliza principalmente para mostrar información visual.

### ¿Cuál de estos dos patrones usa Django?

Django utiliza el patrón MVT.

---

## 3. ¿Cómo se estructura un proyecto en Django?

Un proyecto Django suele organizarse en aplicaciones. Cada aplicación se encarga de una funcionalidad concreta.
En este proyecto se creó una aplicación llamada `libros`.
Los archivos más importantes son:

### Models

Los modelos definen cómo se guardan los datos en la base de datos.

Por ejemplo, el modelo `Libro` contiene campos como:

- título
- autor
- descripción
- fecha de publicación
- ISBN

### Views

Las vistas contienen la lógica de la aplicación.
Reciben solicitudes del usuario, interactúan con los modelos y devuelven una respuesta.
Por ejemplo:
- mostrar todos los libros
- crear un nuevo libro
- editar un libro existente
- eliminar un libro

### Templates

Los templates son archivos HTML que muestran la información al usuario.
Django permite insertar datos dinámicos dentro del HTML utilizando su propio lenguaje de templates.

### URLs

Las URLs conectan una dirección web con una vista.
Por ejemplo:

- `/libros/` → mostrar lista de libros.
- `/libros/crear/` → crear libro.

### ¿Para qué se usa el signo `%` en los templates?

En Django se utiliza la sintaxis `{% %}` para escribir instrucciones dentro de los templates.
Por ejemplo:

```html
{% for libro in libros %}
```

## 4. ¿Cuál es el flujo de datos entre un formulario HTML y la base de datos en Django?

El flujo funciona de la siguiente manera:

1. El usuario completa un formulario HTML.
2. La información se envía mediante una petición HTTP.
3. La vista recibe esos datos.
4. Django valida la información mediante un formulario.
5. El modelo guarda los datos en la base de datos.
6. Django devuelve una respuesta.
7. El template muestra la información actualizada.

En este proyecto, cuando se crea un libro:

- el usuario completa el formulario,
- la vista procesa los datos,
- el modelo `Libro` guarda la información,
- y luego la lista de libros se actualiza.

---

## 5. ¿Qué herramientas o comandos ofrece Django para facilitar el desarrollo de un CRUD?

### `startproject`

Crea la estructura inicial del proyecto Django.

### `startapp`

Crea una nueva aplicación dentro del proyecto.

### `makemigrations`

Detecta cambios en los modelos y prepara migraciones.

### `migrate`

Aplica las migraciones en la base de datos.

### `runserver`

Inicia el servidor local de desarrollo.

### `ModelForm`

Permite crear formularios automáticamente a partir de modelos.

### `admin`

Panel de administración incorporado por Django para gestionar datos de manera visual.

### `createsuperuser`

Crea un usuario administrador para acceder al panel de administración.

---

## 6. ¿Cómo funciona el Admin de Django?

Django incluye un panel de administración listo para usar.

Este panel permite gestionar los datos almacenados en la base de datos sin necesidad de programar una interfaz desde cero.

Desde el admin se pueden:

- crear registros,
- editarlos,
- eliminarlos,
- visualizarlos.

Para acceder al admin es necesario:

1. Crear un superusuario.
2. Registrar el modelo en `admin.py`.
3. Ejecutar el servidor.
4. Entrar a `/admin`.

En este proyecto, el admin permite gestionar los libros cargados.