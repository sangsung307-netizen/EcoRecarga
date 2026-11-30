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
    Recompensa,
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

        # 3. Crear nuevo material reciclable (solo Admin General)
        if accion == "crear_material":
            if not es_superadmin:
                messages.error(request, "No tienes permisos para gestionar materiales.")
                return redirect("panel_admin")

            nombre_mat = request.POST.get("nombre_material", "").strip()
            puntos_kg_raw = request.POST.get("puntos_por_kg", "").strip()

            try:
                puntos_kg = int(puntos_kg_raw)
                if not nombre_mat or puntos_kg <= 0:
                    raise ValueError
                Material.objects.create(nombre=nombre_mat, puntos_por_kg=puntos_kg)
                messages.success(request, f"Material '{nombre_mat}' ({puntos_kg} pts/kg) agregado.")
            except ValueError:
                messages.error(request, "Ingresa un nombre válido y puntos por kg mayores a 0.")
            return redirect(f"{reverse('panel_admin')}?tab=catalogo")

        # 4. Eliminar material (solo Admin General)
        if accion == "eliminar_material":
            if not es_superadmin:
                return redirect("panel_admin")

            mat_id = request.POST.get("material_id")
            Material.objects.filter(pk=mat_id).delete()
            messages.success(request, "Material eliminado del catálogo.")
            return redirect(f"{reverse('panel_admin')}?tab=catalogo")

        # 5. Crear nueva recompensa (solo Admin General)
        if accion == "crear_recompensa":
            if not es_superadmin:
                messages.error(request, "No tienes permisos para gestionar recompensas.")
                return redirect("panel_admin")

            nombre_rec = request.POST.get("nombre_recompensa", "").strip()
            costo_raw = request.POST.get("costo_puntos", "").strip()

            try:
                costo = int(costo_raw)
                if not nombre_rec or costo <= 0:
                    raise ValueError
                Recompensa.objects.create(
                    nombre=nombre_rec,
                    costo_puntos=costo,
                    disponible=True,
                )
                messages.success(request, f"Recompensa '{nombre_rec}' ({costo} pts) agregada.")
            except ValueError:
                messages.error(request, "Ingresa un nombre válido y un costo en puntos mayor a 0.")
            return redirect(f"{reverse('panel_admin')}?tab=catalogo")

        # 6. Activar / desactivar o eliminar recompensa (solo Admin General)
        if accion == "toggle_recompensa":
            if not es_superadmin:
                return redirect("panel_admin")

            rec = Recompensa.objects.filter(pk=request.POST.get("recompensa_id")).first()
            if rec:
                rec.disponible = not rec.disponible
                rec.save()
                estado = "activada" if rec.disponible else "pausada"
                messages.success(request, f"Recompensa '{rec.nombre}' {estado}.")
            return redirect(f"{reverse('panel_admin')}?tab=catalogo")

        if accion == "eliminar_recompensa":
            if not es_superadmin:
                return redirect("panel_admin")

            Recompensa.objects.filter(pk=request.POST.get("recompensa_id")).delete()
            messages.success(request, "Recompensa eliminada.")
            return redirect(f"{reverse('panel_admin')}?tab=catalogo")

        # 7. Crear Encargado / Operador de Local (solo Admin General)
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

        # 8. Eliminar Encargado de Local (solo Admin General)
        if accion == "eliminar_operador":
            if not es_superadmin:
                messages.error(request, "No tienes permisos para eliminar encargados.")
                return redirect("panel_admin")

            op_id = request.POST.get("operador_id")
            User.objects.filter(pk=op_id, is_staff=True, is_superuser=False).delete()
            messages.success(request, "Encargado de local eliminado.")
            return redirect(f"{reverse('panel_admin')}?tab=operadores")

        # 9. Registrar nuevo pesaje y acreditar puntos (Admin General y Encargados de Local)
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
    materiales = Material.objects.all().order_by("nombre")
    recompensas = Recompensa.objects.all().order_by("costo_puntos")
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
            "recompensas": recompensas,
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