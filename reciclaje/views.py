from django.shortcuts import redirect, render
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Ciudadano, PuntoAcopio


def _es_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def _resolver_username(identificador):
    if '@' in identificador:
        usuario_obj = User.objects.filter(email__iexact=identificador).first()
        if usuario_obj:
            return usuario_obj.username
    return identificador


@login_required(login_url='login_ciudadano')
def vista_ciudadano(request):
    if _es_admin(request.user):
        return redirect('/administrador/')

    ciudadano = Ciudadano.objects.filter(usuario=request.user).first()
    if ciudadano is None:
        messages.error(request, 'No se encontró tu perfil de ciudadano asociado.')
        return redirect('login_ciudadano')

    puntos_acopio = PuntoAcopio.objects.all()
    contexto = {
        'ciudadano': ciudadano,
        'puntos_acopio': puntos_acopio,
    }
    return render(request, 'reciclaje/ciudadano.html', contexto)


@login_required(login_url='login_ciudadano')
def canje_recompensas(request):
    if _es_admin(request.user):
        return redirect('/administrador/')

    ciudadano = Ciudadano.objects.filter(usuario=request.user).first()
    return render(request, 'reciclaje/canje.html', {'ciudadano': ciudadano})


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
    return redirect('index')