from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render
from reciclaje.models import Ciudadano, Material, PuntoAcopio, RegistroReciclaje


def panel_admin(request):
    puntos_acopio = PuntoAcopio.objects.all()
    materiales = Material.objects.all()

    if request.method == "POST":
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
                peso_kg=peso,
                puntos_otorgados=puntos_ganados,
            )
            ciudadano.puntos_acumulados = (ciudadano.puntos_acumulados or 0) + puntos_ganados
            ciudadano.save()

        messages.success(
            request,
            f"Pesaje registrado: se sumaron {puntos_ganados} puntos a {ciudadano.nombre}.",
        )
        return redirect("panel_admin")

    return render(
        request,
        "administrador/index.html",
        {
            "puntos_acopio": puntos_acopio,
            "materiales": materiales,
        },
    )