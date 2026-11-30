
![Logo de EcoRecarga](img/logo.png)

Proyecto final de Programación Computacional III - UGB

# EcoRecarga

INTEGRANTES:
Nancy Noemí González Rivas       SMSS013125,
Fátima Gabriela Pineda López     SMSS010425,
José Daniel Campos Vasquez       SMSS026325,
José Alexander Chicas Luna       SMSS028225

DESCRIPCIÓN DEL PROYECTO

EcoRecarga es una aplicación web en Python que digitaliza y fomenta el reciclaje comunitario. Permite a los ciudadanos ubicar puntos de acopio en un mapa, registrar sus entregas de materiales reciclables y acumular puntos según el peso para canjearlos por recompensas, mientras ofrece a los administradores el control de ubicaciones, inventarios y reportes gráficos de impacto ambiental.

Librerías y versiones:

 asgiref==3.13.0
 Django==6.1.3
 sqlparse==0.6.1
 tzdata==2026.6

 Instalación y ejecución

1. Clonar el repositorio:
git clone https://github.com/sangsung307-netizen/EcoRecarga.git
cd EcoRecarga

2. Crear y activar el entorno virtual:
python -m venv venv
venv\Scripts\activate

3. Instalar las dependencias:
pip install -r requirements.txt

4. Aplicar migraciones y ejecutar el servidor de desarrollo:
python manage.py migrate
python manage.py runserver

5. Abrir la aplicación en el navegador:
http://127.0.0.1:8000/