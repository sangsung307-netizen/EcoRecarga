from django.db import models
from django.contrib.auth.models import User


# 1. Tabla de Usuarios / Perfil
class Ciudadano(models.Model):
    usuario = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True)
    dui = models.CharField(max_length=15, unique=True, null=True, blank=True)
    nombre = models.CharField(max_length=100)
    puntos_acumulados = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.nombre} ({self.dui or 'Sin DUI'})"


# 2. Tabla de las sucursales de reciclaje
class PuntoAcopio(models.Model):
    nombre = models.CharField(max_length=100)
    direccion = models.CharField(max_length=200)
    horario = models.CharField(max_length=100)
    materiales_aceptados = models.CharField(max_length=200)

    def __str__(self):
        return self.nombre


# 3. Tabla de Materiales reciclables
class Material(models.Model):
    nombre = models.CharField(max_length=100)
    puntos_por_kg = models.IntegerField(default=10)

    def __str__(self):
        return f"{self.nombre} ({self.puntos_por_kg} pts/kg)"


# 4. Tabla del registro de pesaje con auditoría de quién acreditó los puntos
class RegistroReciclaje(models.Model):
    ciudadano = models.ForeignKey(Ciudadano, on_delete=models.CASCADE)
    punto_acopio = models.ForeignKey(PuntoAcopio, on_delete=models.SET_NULL, null=True, blank=True)
    material = models.ForeignKey(Material, on_delete=models.CASCADE)
    registrado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    peso_kg = models.DecimalField(max_digits=5, decimal_places=2)
    puntos_otorgados = models.IntegerField()
    fecha = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.peso_kg}kg de {self.material.nombre} - {self.ciudadano.nombre}"


# 5. Tabla del catálogo de premios disponibles
class Recompensa(models.Model):
    nombre = models.CharField(max_length=100)
    costo_puntos = models.IntegerField()
    disponible = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.nombre} ({self.costo_puntos} pts)"


# 6. Tabla para guardar cuando alguien cambia sus puntos por un premio
class CanjeRecompensa(models.Model):
    ciudadano = models.ForeignKey(Ciudadano, on_delete=models.CASCADE)
    recompensa = models.ForeignKey(Recompensa, on_delete=models.CASCADE)
    fecha_canje = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.ciudadano.nombre} canjeó {self.recompensa.nombre}"


# Alias exactos requeridos por el Módulo 1
Perfil = Ciudadano
Pesaje = RegistroReciclaje
Canje = CanjeRecompensa