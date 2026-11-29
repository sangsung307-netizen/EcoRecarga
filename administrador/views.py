from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import redirect, render
from django.urls import reverse
from reciclaje.models import (
    CanjeRecompensa,
    Ciudadano,
    Material,
    PuntoAcopio,
    RegistroReciclaje,
)


@login_required(login_url="login_admin")
def panel_admin(request):
    if not (request.user.is_staff or request.user.is_superuser):
        return redirect("vista_ciudadano")

    es_superadmin = request.user.is_superuser

    if request.method == "POST":
        accion = request.POST.get("accion", "registrar_pesaje")

        # 1. Crear nuevo punto de acopio (solo Admin General)
        if accion == "crear_punto":
            if not es_superadmin:
                messages.error(request, "No tienes permisos para gestionar puntos de acopio.")
                return redirect("panel_admin")

            nombre = request.POST.get("nombre", "").strip()
            direccion = request.POST.get("direccion", "").strip()
            horario = request.POST.get("horario", "").strip()
            materiales_aceptados = request.POST.get("materiales_aceptados", "").strip()

            if not nombre or not direccion or not horario or not materiales_aceptados:
                messages.error(request, "Completa todos los campos del punto de acopio.")
            else:
                PuntoAcopio.objects.create(
                    nombre=nombre,
                    direccion=direccion,
                    horario=horario,
                    materiales_aceptados=materiales_aceptados,
                )
                messages.success(request, f"Punto de acopio '{nombre}' agregado correctamente.")
            return redirect(f"{reverse('panel_admin')}?tab=puntos")

        # 2. Eliminar punto de acopio (solo Admin General)
        if accion == "eliminar_punto":
            if not es_superadmin:
                messages.error(request, "No tienes permisos para eliminar puntos de acopio.")
                return redirect("panel_admin")

            punto_id = request.POST.get("punto_id")
            PuntoAcopio.objects.filter(pk=punto_id).delete()
            messages.success(request, "Punto de acopio eliminado.")
            return redirect(f"{reverse('panel_admin')}?tab=puntos")

        # 3. Crear Encargado / Operador de Local (solo Admin General)
        if accion == "crear_operador":
            if not es_superadmin:
                messages.error(request, "No tienes permisos para crear encargados de local.")
                return redirect("panel_admin")

            nombre_op = request.POST.get("nombre_operador", "").strip()
            usuario_op = request.POST.get("usuario_operador", "").strip().lower()
            password_op = request.POST.get("password_operador", "")

            if not nombre_op or not usuario_op or not password_op:
                messages.error(request, "Completa nombre, usuario y contraseña del encargado.")
            elif User.objects.filter(username__iexact=usuario_op).exists():
                messages.error(request, "Ese usuario ya existe. Elige otro identificador.")
            else:
                User.objects.create_user(
                    username=usuario_op,
                    first_name=nombre_op,
                    password=password_op,
                    is_staff=True,
                    is_superuser=False,
                )
                messages.success(
                    request,
                    f"Encargado de local '{nombre_op}' ({usuario_op}) creado correctamente.",
                )
            return redirect(f"{reverse('panel_admin')}?tab=operadores")

        # 4. Eliminar Encargado de Local (solo Admin General)
        if accion == "eliminar_operador":
            if not es_superadmin:
                messages.error(request, "No tienes permisos para eliminar encargados.")
                return redirect("panel_admin")

            op_id = request.POST.get("operador_id")
            User.objects.filter(pk=op_id, is_staff=True, is_superuser=False).delete()
            messages.success(request, "Encargado de local eliminado.")
            return redirect(f"{reverse('panel_admin')}?tab=operadores")

        # 5. Registrar nuevo pesaje y acreditar puntos (Admin General y Encargados de Local)
        dato_ciudadano = request.POST.get("usuario", "").strip()
        punto_id = request.POST.get("punto_acopio")
        material_id = request.POST.get("material")
        peso_texto = request.POST.get("peso", "").strip().replace(",", ".")

        if not dato_ciudadano or not material_id or not peso_texto:
            messages.error(request, "Completa el usuario/DUI, el material y el peso.")
            return redirect("panel_admin")

        try:
            peso = Decimal(peso_texto)
            if peso <= 0:
                raise InvalidOperation
        except InvalidOperation:
            messages.error(request, "Ingresa un peso válido mayor a 0.")
            return redirect("panel_admin")

        ciudadano = Ciudadano.objects.filter(
            Q(dui__iexact=dato_ciudadano)
            | Q(usuario__username__iexact=dato_ciudadano)
            | Q(nombre__icontains=dato_ciudadano)
        ).first()

        if not ciudadano:
            messages.error(request, "No se encontró un ciudadano con ese DUI, usuario o nombre.")
            return redirect("panel_admin")

        material = Material.objects.filter(pk=material_id).first()
        if not material:
            messages.error(request, "El material seleccionado no existe.")
            return redirect("panel_admin")

        punto = PuntoAcopio.objects.filter(pk=punto_id).first() if punto_id else None
        puntos_ganados = int(peso * Decimal(str(material.puntos_por_kg)))

        with transaction.atomic():
            RegistroReciclaje.objects.create(
                ciudadano=ciudadano,
                punto_acopio=punto,
                material=material,
                registrado_por=request.user,
                peso_kg=peso,
                puntos_otorgados=puntos_ganados,
            )
            ciudadano.puntos_acumulados = (ciudadano.puntos_acumulados or 0) + puntos_ganados
            ciudadano.save()

        messages.success(
            request,
            f"Pesaje registrado por {request.user.username}: +{puntos_ganados} pts acreditados a {ciudadano.nombre}.",
        )
        return redirect("panel_admin")

    puntos_acopio = PuntoAcopio.objects.all()
    materiales = Material.objects.all()
    ciudadanos = Ciudadano.objects.select_related("usuario").order_by("-puntos_acumulados", "nombre")
    operadores = User.objects.filter(is_staff=True, is_superuser=False).order_by("first_name", "username")

    ultimos_pesajes = (
        RegistroReciclaje.objects.select_related("ciudadano", "material", "punto_acopio", "registrado_por")
        .order_by("-fecha")[:15]
    )
    mis_pesajes = (
        RegistroReciclaje.objects.filter(registrado_por=request.user)
        .select_related("ciudadano", "material", "punto_acopio")
        .order_by("-fecha")[:10]
    )
    ultimos_canjes = (
        CanjeRecompensa.objects.select_related("ciudadano", "recompensa")
        .order_by("-fecha_canje")[:15]
    )

    total_kilos = RegistroReciclaje.objects.aggregate(total=Sum("peso_kg"))["total"] or Decimal("0.00")
    total_puntos = RegistroReciclaje.objects.aggregate(total=Sum("puntos_otorgados"))["total"] or 0
    total_canjes = CanjeRecompensa.objects.count()

    tab_activa = request.GET.get("tab", "entrega") if es_superadmin else "entrega"

    return render(
        request,
        "administrador/index.html",
        {
            "es_superadmin": es_superadmin,
            "puntos_acopio": puntos_acopio,
            "materiales": materiales,
            "ciudadanos": ciudadanos,
            "operadores": operadores,
            "ultimos_pesajes": ultimos_pesajes,
            "mis_pesajes": mis_pesajes,
            "ultimos_canjes": ultimos_canjes,
            "total_kilos": total_kilos,
            "total_puntos": total_puntos,
            "total_canjes": total_canjes,
            "tab_activa": tab_activa,
        },
    )