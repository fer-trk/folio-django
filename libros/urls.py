from django.urls import path
from . import views

urlpatterns = [
    path('', views.lista_libros, name='lista_libros'),
    path('objetivo/', views.objetivo_lectura, name='objetivo_lectura'),
    path('listas/', views.listas_lectura, name='listas_lectura'),
    path('listas/crear/', views.crear_lista, name='crear_lista'),
    path('listas/<int:lista_id>/editar/', views.editar_lista, name='editar_lista'),
    path('listas/<int:lista_id>/eliminar/', views.eliminar_lista, name='eliminar_lista'),
    path('etiquetas/', views.gestionar_etiquetas, name='gestionar_etiquetas'),
    path('etiquetas/<int:etiqueta_id>/eliminar/', views.eliminar_etiqueta, name='eliminar_etiqueta'),
    path('<int:libro_id>/notas/crear/', views.crear_nota, name='crear_nota'),
    path('<int:libro_id>/notas/<int:nota_id>/editar/', views.editar_nota, name='editar_nota'),
    path('<int:libro_id>/notas/<int:nota_id>/eliminar/', views.eliminar_nota, name='eliminar_nota'),
    path('crear/', views.crear_libro, name='crear_libro'),
    path('<int:libro_id>/', views.detalle_libro, name='detalle_libro'),
    path('<int:libro_id>/editar/', views.editar_libro, name='editar_libro'),
    path('<int:libro_id>/eliminar/', views.eliminar_libro, name='eliminar_libro'),
]