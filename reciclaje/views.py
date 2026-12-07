import json
from decimal import Decimal
from django.db.models import Sum
from django.shortcuts import redirect, render
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import (
    Ciudadano,
    PuntoAcopio,
    Material,
    RegistroReciclaje,
    Recompensa,
    CanjeRecompensa,
)


def _es_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def _resolver_username(identificador):
    if '@' in identificador:
        usuario_obj = User.objects.filter(email__iexact=identificador).first()
        if usuario_obj:
            return usuario_obj.username
    return identificador


def _asegurar_datos_iniciales():
    if PuntoAcopio.objects.count() == 0:
        PuntoAcopio.objects.create(
            nombre='Centro de Acopio UGB San Miguel',
            direccion='Campus Universitario UGB, San Miguel',
            horario='Lunes a Viernes 8:00 AM - 5:00 PM',
            materiales_aceptados='Plástico PET, Aluminio, Cartón y Vidrio',
            latitud=13.4834,
            longitud=-88.1833,
        )
        PuntoAcopio.objects.create(
            nombre='Punto Ecológico Parque Central',
            direccion='Barrio El Centro, frente al parque central, Ciudad Barrios',
            horario='Lunes a Sábado 8:00 AM - 4:00 PM',
            materiales_aceptados='Plástico PET, Aluminio y Cartón',
            latitud=13.7669,
            longitud=-88.2669,
        )
    else:
        for p in PuntoAcopio.objects.filter(latitud__isnull=True) | PuntoAcopio.objects.filter(longitud__isnull=True):
            texto = f"{p.nombre} {p.direccion}".lower()
            if 'barrios' in texto:
                p.latitud = 13.7669
                p.longitud = -88.2669
            else:
                p.latitud = 13.4834
                p.longitud = -88.1833
            p.save()

    if Material.objects.count() == 0:
        Material.objects.create(nombre='Plástico PET', puntos_por_kg=10)
        Material.objects.create(nombre='Aluminio / Latas', puntos_por_kg=20)
        Material.objects.create(nombre='Cartón y Papel', puntos_por_kg=5)

    if Recompensa.objects.filter(disponible=True).count() == 0:
        Recompensa.objects.create(
            nombre='☕ Café gratis en cafetería local',
            local_aliado='Cafetería Universitaria UGB',
            costo_puntos=300,
            disponible=True,
        )
        Recompensa.objects.create(
            nombre='🚌 Pasaje de autobús gratis',
            local_aliado='Transporte Urbano San Miguel',
            costo_puntos=400,
            disponible=True,
        )
        Recompensa.objects.create(
            nombre='🛍️ 20% de descuento en eco-tienda',
            local_aliado='Eco-Tienda Verde El Centro',
            costo_puntos=500,
            disponible=True,
        )


@login_required(login_url='login_ciudadano')
def vista_ciudadano(request):
    if _es_admin(request.user):
        return redirect('/administrador/')

    _asegurar_datos_iniciales()

    ciudadano = Ciudadano.objects.filter(usuario=request.user).first()
    if ciudadano is None:
        messages.error(request, 'No se encontró tu perfil de ciudadano asociado.')
        return redirect('login_ciudadano')

    puntos_acopio = PuntoAcopio.objects.all()
    puntos_lista = [
        {
            'id': p.id,
            'nombre': p.nombre,
            'direccion': p.direccion,
            'horario': p.horario,
            'materiales_aceptados': p.materiales_aceptados,
            'latitud': p.latitud,
            'longitud': p.longitud,
        }
        for p in puntos_acopio
    ]

    historial_reciclaje = (
        RegistroReciclaje.objects.filter(ciudadano=ciudadano)
        .select_related('material', 'punto_acopio')
        .order_by('-fecha')
    )
    historial_canjes = (
        CanjeRecompensa.objects.filter(ciudadano=ciudadano)
        .select_related('recompensa')
        .order_by('-fecha_canje')
    )

    recompensas_desbloqueadas = list(
        Recompensa.objects.filter(disponible=True, costo_puntos__lte=ciudadano.puntos_acumulados)
        .order_by('costo_puntos')
        .values_list('nombre', flat=True)
    )

    ultimo_pesaje = historial_reciclaje.first()
    total_kg = historial_reciclaje.aggregate(total=Sum('peso_kg'))['total'] or Decimal('0.00')
    co2_ahorrado = round(float(total_kg) * 1.5, 2)

    contexto = {
        'ciudadano': ciudadano,
        'puntos_acopio': puntos_acopio,
        'puntos_json': json.dumps(puntos_lista),
        'historial_reciclaje': historial_reciclaje,
        'historial_canjes': historial_canjes,
        'recompensas_desbloqueadas_json': json.dumps(recompensas_desbloqueadas),
        'ultimo_pesaje_id': ultimo_pesaje.id if ultimo_pesaje else 0,
        'ultimo_pesaje_pts': ultimo_pesaje.puntos_otorgados if ultimo_pesaje else 0,
        'ultimo_pesaje_mat': ultimo_pesaje.material.nombre if ultimo_pesaje else '',
        'total_kg': total_kg,
        'co2_ahorrado': co2_ahorrado,
    }
    return render(request, 'reciclaje/ciudadano.html', contexto)


@login_required(login_url='login_ciudadano')
def canje_recompensas(request):
    if _es_admin(request.user):
        return redirect('/administrador/')

    _asegurar_datos_iniciales()

    ciudadano = Ciudadano.objects.filter(usuario=request.user).first()
    if ciudadano is None:
        messages.error(request, 'No se encontró tu perfil de ciudadano asociado.')
        return redirect('login_ciudadano')

    if request.method == 'POST':
        recompensa_id = request.POST.get('recompensa_id')
        recompensa = Recompensa.objects.filter(id=recompensa_id, disponible=True).first()

        if recompensa is None:
            messages.error(request, 'La recompensa seleccionada no está disponible.')
            return redirect('canje_recompensas')

        if ciudadano.puntos_acumulados >= recompensa.costo_puntos:
            ciudadano.puntos_acumulados -= recompensa.costo_puntos
            ciudadano.save()
            nuevo_canje = CanjeRecompensa.objects.create(
                ciudadano=ciudadano,
                recompensa=recompensa,
            )
            local_txt = f" en {recompensa.local_aliado}" if recompensa.local_aliado else ""
            messages.success(
                request,
                f'¡Canje exitoso! Canjeaste "{recompensa.nombre}"{local_txt} (-{recompensa.costo_puntos} pts). '
                f'Tu código de cupón para reclamarlo es: {nuevo_canje.codigo_ticket}',
            )
        else:
            faltantes = recompensa.costo_puntos - ciudadano.puntos_acumulados
            messages.error(
                request,
                f'Puntos insuficientes. Te faltan {faltantes} pts para "{recompensa.nombre}".',
            )

        return redirect('canje_recompensas')

    recompensas_qs = Recompensa.objects.filter(disponible=True).order_by('costo_puntos')
    recompensas = []
    for r in recompensas_qs:
        r.puede_canjear = ciudadano.puntos_acumulados >= r.costo_puntos
        r.puntos_faltantes = max(0, r.costo_puntos - ciudadano.puntos_acumulados)
        recompensas.append(r)

    historial_canjes = (
        CanjeRecompensa.objects.filter(ciudadano=ciudadano)
        .select_related('recompensa')
        .order_by('-fecha_canje')
    )

    contexto = {
        'ciudadano': ciudadano,
        'recompensas': recompensas,
        'historial_canjes': historial_canjes,
    }
    return render(request, 'reciclaje/canje.html', contexto)


def index(request):
    return render(request, 'reciclaje/inicio.html')


def login_ciudadano(request):
    if request.method == 'POST':
        identificador = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        username = _resolver_username(identificador)

        user = authenticate(request, username=username, password=password)

        if user is not None and not _es_admin(user):
            login(request, user)
            return redirect('vista_ciudadano')
        elif user is not None and _es_admin(user):
            messages.error(request, 'Esta cuenta pertenece a administración. Usa el portal administrativo.')
        else:
            messages.error(request, 'Correo o contraseña incorrectos.')

    return render(request, 'reciclaje/login_ciudadano.html')


def login_admin(request):
    if request.method == 'POST':
        identificador = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        username = _resolver_username(identificador)

        user = authenticate(request, username=username, password=password)

        if user is not None and _es_admin(user):
            login(request, user)
            return redirect('/administrador/')
        elif user is not None:
            messages.error(request, 'Esta cuenta no tiene permisos de administrador.')
        else:
            messages.error(request, 'Credenciales de administrador inválidas.')

    return render(request, 'reciclaje/login_admin.html')


def registro_usuario(request):
    if request.method == 'POST':
        nombre = request.POST.get('nombre', '').strip()
        dui_raw = request.POST.get('dui', '').strip()
        dui = dui_raw if dui_raw else None
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')

        if not nombre or not email or not password:
            messages.error(request, 'Completa nombre, correo y contraseña.')
            return render(request, 'reciclaje/registro.html')

        if User.objects.filter(username__iexact=email).exists() or User.objects.filter(email__iexact=email).exists():
            messages.error(request, 'Ese correo electrónico ya está registrado.')
            return render(request, 'reciclaje/registro.html')

        if dui and Ciudadano.objects.filter(dui__iexact=dui).exists():
            messages.error(request, 'Ese número de DUI ya está registrado.')
            return render(request, 'reciclaje/registro.html')

        user = User.objects.create_user(
            username=email,
            email=email,
            password=password,
            first_name=nombre,
        )
        Ciudadano.objects.create(
            usuario=user,
            dui=dui,
            nombre=nombre,
            puntos_acumulados=0,
        )

        messages.success(request, 'Cuenta creada correctamente. Ya puedes iniciar sesión.')
        return redirect('login_ciudadano')

    return render(request, 'reciclaje/registro.html')


def cerrar_sesion(request):
    logout(request)
    return redirect('inicio')