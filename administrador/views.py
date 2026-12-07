from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from reciclaje.models import (
    CanjeRecompensa,
    Ciudadano,
    Material,
    PuntoAcopio,
    Recompensa,
    RegistroReciclaje,
)


def _parse_coord(valor_str):
    if not valor_str:
        return None
    try:
        return float(valor_str.strip().replace(",", "."))
    except ValueError:
        return None


@login_required(login_url="login_admin")
def panel_admin(request):
    if not (request.user.is_staff or request.user.is_superuser):
        return redirect("vista_ciudadano")

    es_superadmin = request.user.is_superuser
    tipo_operador = (request.user.last_name or "").strip().upper()
    local_tienda = (request.user.email or request.user.first_name or "").strip() if tipo_operador == "TIENDA" else ""
    punto_asignado = (request.user.email or "").strip() if tipo_operador == "ACOPIO" else ""
    puede_pesar = es_superadmin or tipo_operador in ("ACOPIO", "")
    puede_validar_cupon = es_superadmin or tipo_operador in ("TIENDA", "")

    if request.method == "POST":
        accion = request.POST.get("accion", "registrar_pesaje")

        # 0. Validar cupón de canje en tienda / comercio colaborador
        if accion == "validar_canje":
            if not puede_validar_cupon:
                messages.error(request, "Tu cuenta es de Punto de Acopio; no tiene permisos para validar cupones de tienda.")
                return redirect("panel_admin")

            codigo_raw = request.POST.get("codigo_canje", "").strip().upper()
            if not codigo_raw:
                messages.error(request, "Ingresa el código del cupón a validar.")
                return redirect("panel_admin")

            with transaction.atomic():
                qs = CanjeRecompensa.objects.select_for_update().select_related("ciudadano", "recompensa", "validado_por")
                canje = qs.filter(codigo__iexact=codigo_raw).first()

                if not canje and codigo_raw.startswith("ECO-") and codigo_raw[4:].isdigit():
                    canje = qs.filter(pk=int(codigo_raw[4:])).first()

                if not canje:
                    messages.error(
                        request,
                        f'❌ CÓDIGO INVÁLIDO: No existe ningún cupón con el código "{codigo_raw}". Verifica que esté bien escrito.',
                    )
                else:
                    local_premio = (canje.recompensa.local_aliado or "").strip()
                    if tipo_operador == "TIENDA" and local_tienda and local_premio.lower() != local_tienda.lower():
                        messages.error(
                            request,
                            f'❌ CUPÓN DE OTRO COMERCIO: El premio "{canje.recompensa.nombre}" corresponde a "{local_premio}" '
                            f'y no puede canjearse en "{local_tienda}".',
                        )
                    elif canje.entregado:
                        quien = f" por {canje.validado_por.username}" if canje.validado_por else ""
                        cuando = (
                            timezone.localtime(canje.fecha_entrega).strftime("el %d/%m/%Y a las %H:%M")
                            if canje.fecha_entrega
                            else ""
                        )
                        messages.warning(
                            request,
                            f'⚠️ CUPÓN YA USADO ({canje.codigo_ticket}): El premio "{canje.recompensa.nombre}" '
                            f'para {canje.ciudadano.nombre} ya fue entregado {cuando}{quien}.',
                        )
                    else:
                        canje.entregado = True
                        canje.fecha_entrega = timezone.now()
                        canje.validado_por = request.user
                        canje.save()
                        local_nombre = local_premio or "Comercio Aliado"
                        messages.success(
                            request,
                            f'✅ CUPÓN VÁLIDO ({canje.codigo_ticket}): Entregar "{canje.recompensa.nombre}" '
                            f'al ciudadano {canje.ciudadano.nombre} (Comercio: {local_nombre}).',
                        )
            return redirect("panel_admin")

        # 1. Crear nuevo punto de acopio (solo Admin General)
        if accion == "crear_punto":
            if not es_superadmin:
                messages.error(request, "No tienes permisos para gestionar puntos de acopio.")
                return redirect("panel_admin")

            nombre = request.POST.get("nombre", "").strip()
            direccion = request.POST.get("direccion", "").strip()
            horario = request.POST.get("horario", "").strip()
            materiales_aceptados = request.POST.get("materiales_aceptados", "").strip()
            latitud = _parse_coord(request.POST.get("latitud"))
            longitud = _parse_coord(request.POST.get("longitud"))

            if not nombre or not direccion or not horario or not materiales_aceptados:
                messages.error(request, "Completa todos los campos obligatorios del punto de acopio.")
            else:
                PuntoAcopio.objects.create(
                    nombre=nombre,
                    direccion=direccion,
                    horario=horario,
                    materiales_aceptados=materiales_aceptados,
                    latitud=latitud,
                    longitud=longitud,
                )
                messages.success(request, f"Punto de acopio '{nombre}' agregado correctamente.")
            return redirect(f"{reverse('panel_admin')}?tab=puntos")

        # 2. Editar punto de acopio existente (solo Admin General)
        if accion == "editar_punto":
            if not es_superadmin:
                return redirect("panel_admin")

            punto = PuntoAcopio.objects.filter(pk=request.POST.get("punto_id")).first()
            if punto:
                nombre = request.POST.get("nombre", "").strip()
                direccion = request.POST.get("direccion", "").strip()
                horario = request.POST.get("horario", "").strip()
                materiales_aceptados = request.POST.get("materiales_aceptados", "").strip()
                latitud = _parse_coord(request.POST.get("latitud"))
                longitud = _parse_coord(request.POST.get("longitud"))

                if nombre and direccion and horario and materiales_aceptados:
                    punto.nombre = nombre
                    punto.direccion = direccion
                    punto.horario = horario
                    punto.materiales_aceptados = materiales_aceptados
                    punto.latitud = latitud
                    punto.longitud = longitud
                    punto.save()
                    messages.success(request, f"Punto de acopio '{nombre}' actualizado.")
                else:
                    messages.error(request, "No dejes campos vacíos al editar el punto.")
            return redirect(f"{reverse('panel_admin')}?tab=puntos")

        # 3. Eliminar punto de acopio (solo Admin General)
        if accion == "eliminar_punto":
            if not es_superadmin:
                messages.error(request, "No tienes permisos para eliminar puntos de acopio.")
                return redirect("panel_admin")

            punto_id = request.POST.get("punto_id")
            PuntoAcopio.objects.filter(pk=punto_id).delete()
            messages.success(request, "Punto de acopio eliminado.")
            return redirect(f"{reverse('panel_admin')}?tab=puntos")

        # 4. Crear o editar material reciclable (solo Admin General)
        if accion == "crear_material":
            if not es_superadmin:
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

        if accion == "editar_material":
            if not es_superadmin:
                return redirect("panel_admin")

            mat = Material.objects.filter(pk=request.POST.get("material_id")).first()
            try:
                nombre_mat = request.POST.get("nombre_material", "").strip()
                puntos_kg = int(request.POST.get("puntos_por_kg", "").strip())
                if mat and nombre_mat and puntos_kg > 0:
                    mat.nombre = nombre_mat
                    mat.puntos_por_kg = puntos_kg
                    mat.save()
                    messages.success(request, f"Material '{nombre_mat}' actualizado.")
            except ValueError:
                messages.error(request, "Datos inválidos al actualizar el material.")
            return redirect(f"{reverse('panel_admin')}?tab=catalogo")

        if accion == "eliminar_material":
            if not es_superadmin:
                return redirect("panel_admin")

            Material.objects.filter(pk=request.POST.get("material_id")).delete()
            messages.success(request, "Material eliminado del catálogo.")
            return redirect(f"{reverse('panel_admin')}?tab=catalogo")

        # 5. Crear, editar, pausar o eliminar recompensa y local colaborador (solo Admin General)
        if accion == "crear_recompensa":
            if not es_superadmin:
                return redirect("panel_admin")

            nombre_rec = request.POST.get("nombre_recompensa", "").strip()
            local_aliado = request.POST.get("local_aliado", "").strip() or "Comercio Aliado EcoRecarga"
            costo_raw = request.POST.get("costo_puntos", "").strip()

            try:
                costo = int(costo_raw)
                if not nombre_rec or costo <= 0:
                    raise ValueError
                Recompensa.objects.create(
                    nombre=nombre_rec,
                    local_aliado=local_aliado,
                    costo_puntos=costo,
                    disponible=True,
                )
                messages.success(
                    request,
                    f"Recompensa '{nombre_rec}' en {local_aliado} ({costo} pts) agregada.",
                )
            except ValueError:
                messages.error(request, "Ingresa un nombre válido y un costo en puntos mayor a 0.")
            return redirect(f"{reverse('panel_admin')}?tab=catalogo")

        if accion == "editar_recompensa":
            if not es_superadmin:
                return redirect("panel_admin")

            rec = Recompensa.objects.filter(pk=request.POST.get("recompensa_id")).first()
            try:
                nombre_rec = request.POST.get("nombre_recompensa", "").strip()
                local_aliado = request.POST.get("local_aliado", "").strip() or "Comercio Aliado EcoRecarga"
                costo = int(request.POST.get("costo_puntos", "").strip())
                if rec and nombre_rec and costo > 0:
                    rec.nombre = nombre_rec
                    rec.local_aliado = local_aliado
                    rec.costo_puntos = costo
                    rec.save()
                    messages.success(request, f"Recompensa '{nombre_rec}' ({local_aliado}) actualizada.")
            except ValueError:
                messages.error(request, "Datos inválidos al editar la recompensa.")
            return redirect(f"{reverse('panel_admin')}?tab=catalogo")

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

        # 6. Crear, editar o eliminar Encargado (Tienda o Punto de Acopio)
        if accion == "crear_operador":
            if not es_superadmin:
                return redirect("panel_admin")

            nombre_op = request.POST.get("nombre_operador", "").strip()
            usuario_op = request.POST.get("usuario_operador", "").strip()
            password_op = request.POST.get("password_operador", "")
            rol_op = request.POST.get("rol_operador", "TIENDA").strip().upper()
            local_asignado = request.POST.get("local_asignado", "").strip()
            punto_op = request.POST.get("punto_asignado", "").strip()

            if rol_op not in ("TIENDA", "ACOPIO"):
                rol_op = "TIENDA"

            destino_asignado = local_asignado if rol_op == "TIENDA" else punto_op

            if not nombre_op or not usuario_op or not password_op:
                messages.error(request, "Completa nombre, usuario y contraseña.")
            elif rol_op == "TIENDA" and not local_asignado:
                messages.error(request, "Indica el Comercio Aliado asignado a esta cuenta de tienda.")
            elif rol_op == "ACOPIO" and not punto_op:
                messages.error(request, "Selecciona el Punto de Acopio asignado a esta cuenta.")
            elif User.objects.filter(username__iexact=usuario_op).exists():
                messages.error(request, "Ese usuario ya existe. Elige otro identificador.")
            else:
                User.objects.create_user(
                    username=usuario_op,
                    first_name=nombre_op,
                    last_name=rol_op,
                    email=destino_asignado,
                    password=password_op,
                    is_staff=True,
                    is_superuser=False,
                )
                etiqueta_rol = f"Tienda ({destino_asignado})" if rol_op == "TIENDA" else f"Punto de Acopio ({destino_asignado})"
                messages.success(
                    request,
                    f"Cuenta de {etiqueta_rol} '{nombre_op}' (usuario: {usuario_op}) creada correctamente.",
                )
            return redirect(f"{reverse('panel_admin')}?tab=operadores")

        if accion == "editar_operador":
            if not es_superadmin:
                return redirect("panel_admin")

            op = User.objects.filter(pk=request.POST.get("operador_id"), is_staff=True, is_superuser=False).first()
            if op:
                nombre_op = request.POST.get("nombre_operador", "").strip()
                usuario_op = request.POST.get("usuario_operador", "").strip()
                rol_op = request.POST.get("rol_operador", "TIENDA").strip().upper()
                local_asignado = request.POST.get("local_asignado", "").strip()
                punto_op = request.POST.get("punto_asignado", "").strip()
                nueva_pass = request.POST.get("password_operador", "").strip()

                if rol_op not in ("TIENDA", "ACOPIO"):
                    rol_op = "TIENDA"

                destino_asignado = local_asignado if rol_op == "TIENDA" else punto_op

                if not nombre_op or not usuario_op:
                    messages.error(request, "El nombre y usuario del encargado no pueden quedar vacíos.")
                elif rol_op == "TIENDA" and not local_asignado:
                    messages.error(request, "Indica el Comercio Aliado asignado para esta cuenta de tienda.")
                elif rol_op == "ACOPIO" and not punto_op:
                    messages.error(request, "Selecciona el Punto de Acopio asignado para esta cuenta.")
                elif User.objects.filter(username__iexact=usuario_op).exclude(pk=op.pk).exists():
                    messages.error(request, "Ese usuario ya está en uso por otra cuenta.")
                else:
                    op.first_name = nombre_op
                    op.username = usuario_op
                    op.last_name = rol_op
                    op.email = destino_asignado
                    if nueva_pass:
                        op.set_password(nueva_pass)
                    op.save()
                    messages.success(request, f"Cuenta '{nombre_op}' ({usuario_op}) actualizada.")
            return redirect(f"{reverse('panel_admin')}?tab=operadores")

        if accion == "eliminar_operador":
            if not es_superadmin:
                return redirect("panel_admin")

            op_id = request.POST.get("operador_id")
            User.objects.filter(pk=op_id, is_staff=True, is_superuser=False).delete()
            messages.success(request, "Operador eliminado.")
            return redirect(f"{reverse('panel_admin')}?tab=operadores")

        # 7. Registrar nuevo pesaje y acreditar puntos (Admin General y Punto de Acopio)
        if not puede_pesar:
            messages.error(request, "Tu cuenta es de Tienda; solo puede validar cupones de premios.")
            return redirect("panel_admin")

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
        if puntos_ganados <= 0:
            messages.error(request, "El peso ingresado es muy bajo para generar al menos 1 punto.")
            return redirect("panel_admin")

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

    # Resumen agrupado de Locales / Comercios Colaboradores
    locales_map = {}
    for rec in recompensas:
        nombre_local = rec.local_aliado or "Comercio Aliado EcoRecarga"
        if nombre_local not in locales_map:
            locales_map[nombre_local] = {
                "nombre": nombre_local,
                "premios": [],
                "total_canjes": 0,
                "reclamados": 0,
            }
        locales_map[nombre_local]["premios"].append(rec.nombre)

    for c in CanjeRecompensa.objects.select_related("recompensa").all():
        nombre_local = c.recompensa.local_aliado or "Comercio Aliado EcoRecarga"
        if nombre_local not in locales_map:
            locales_map[nombre_local] = {
                "nombre": nombre_local,
                "premios": [c.recompensa.nombre],
                "total_canjes": 0,
                "reclamados": 0,
            }
        locales_map[nombre_local]["total_canjes"] += 1
        if c.entregado:
            locales_map[nombre_local]["reclamados"] += 1

    locales_colaboradores = list(locales_map.values())

    ultimos_pesajes = (
        RegistroReciclaje.objects.select_related("ciudadano", "material", "punto_acopio", "registrado_por")
        .order_by("-fecha")[:15]
    )
    mis_pesajes = (
        RegistroReciclaje.objects.filter(registrado_por=request.user)
        .select_related("ciudadano", "material", "punto_acopio")
        .order_by("-fecha")[:10]
    )
    mis_canjes_validados = (
        CanjeRecompensa.objects.filter(validado_por=request.user)
        .select_related("ciudadano", "recompensa")
        .order_by("-fecha_entrega")[:10]
    )
    ultimos_canjes = (
        CanjeRecompensa.objects.select_related("ciudadano", "recompensa", "validado_por")
        .order_by("-fecha_canje")[:20]
    )

    total_kilos = RegistroReciclaje.objects.aggregate(total=Sum("peso_kg"))["total"] or Decimal("0.00")
    total_puntos = RegistroReciclaje.objects.aggregate(total=Sum("puntos_otorgados"))["total"] or 0
    total_canjes = CanjeRecompensa.objects.count()
    total_reclamados = CanjeRecompensa.objects.filter(entregado=True).count()

    tab_activa = request.GET.get("tab", "entrega") if es_superadmin else "entrega"

    return render(
        request,
        "administrador/index.html",
        {
            "es_superadmin": es_superadmin,
            "tipo_operador": tipo_operador,
            "local_tienda": local_tienda,
            "punto_asignado": punto_asignado,
            "puede_pesar": puede_pesar,
            "puede_validar_cupon": puede_validar_cupon,
            "puntos_acopio": puntos_acopio,
            "materiales": materiales,
            "recompensas": recompensas,
            "locales_colaboradores": locales_colaboradores,
            "ciudadanos": ciudadanos,
            "operadores": operadores,
            "ultimos_pesajes": ultimos_pesajes,
            "mis_pesajes": mis_pesajes,
            "mis_canjes_validados": mis_canjes_validados,
            "ultimos_canjes": ultimos_canjes,
            "total_kilos": total_kilos,
            "total_puntos": total_puntos,
            "total_canjes": total_canjes,
            "total_reclamados": total_reclamados,
            "tab_activa": tab_activa,
        },
    )