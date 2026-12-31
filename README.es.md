<p align="center"><img src="assets/logo.png" alt="Logo de Server Boot Kit" width="140"></p>

<h1 align="center">Server Boot Kit</h1>

<p align="center">
  <a href="LICENSE"><img alt="Licencia: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python 3.8+" src="https://img.shields.io/badge/python-3.8%2B-3776ab.svg">
  <img alt="Plataforma: Windows | Linux" src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey.svg">
</p>

[English](README.md) | **Español**

Server Boot Kit convierte una **ISO oficial de servidor** en una **memoria USB que instala el servidor sola**:
descarga y comprueba la ISO, genera el archivo de respuestas (nombre de host, usuario administrador, claves
públicas SSH, red) y lo escribe todo en una memoria USB FAT32. Tiene un asistente gráfico de 7 páginas y una
línea de comandos. Libre, licencia MIT, sin telemetría, sin cuentas, sin ISOs incluidas y sin dependencias de
Python de terceros.

> **Estado: 0.1.0, aún sin probar en hardware real.** Lee [Verificado vs NO verificado](#verificado-vs-no-verificado)
> antes de usarlo con una memoria USB o un servidor reales.

## Características

- Distribuciones: **Ubuntu Server** (autoinstall de cloud-init), **Debian** (preseed), **Rocky Linux** y
  **AlmaLinux** (Kickstart).
- Descarga la ISO oficial actual por HTTPS desde una lista de cuatro servidores del fabricante, con reanudación,
  y **verifica el SHA-256** (opcionalmente también la firma GPG del archivo de sumas, contra una huella que *tú*
  indicas).
- Genera los archivos de respuestas con entrada validada; solo acepta un **hash** de contraseña, nunca una
  contraseña en texto claro.
- Modifica los archivos de arranque de la ISO para que el instalador encuentre el archivo de respuestas en la USB.
- Seguridad primero: id de dispositivo escrito a mano, nunca el disco del sistema, simulación por defecto
  (ver [Modelo de seguridad](#modelo-de-seguridad)).
- Asistente gráfico (tkinter) en **inglés y español**; mensajes de la CLI en ambos idiomas (`--lang es`).
- Solo biblioteca estándar de Python: incluye su propio lector ISO 9660 y su propia implementación de SHA-512 crypt.
- Equipos Windows y Linux (el plan de escritura usa `sgdisk`/`parted` + `mkfs.vfat` en Linux y cmdlets de
  almacenamiento de PowerShell en Windows).

## Cómo funciona

1. **Elige y verifica** una ISO: descarga la oficial actual o usa un archivo local. La suma de comprobación debe
   coincidir para poder continuar.
2. **Describe el servidor**: nombre de host, usuario administrador, claves públicas SSH, contraseña opcional, zona
   horaria, teclado, red DHCP o estática.
3. **Revisa** el archivo de respuestas generado (hash de contraseña enmascarado) y decide la opción «totalmente
   desatendida» (desactivada por defecto).
4. **Elige la memoria USB**: solo se ofrecen dispositivos extraíbles que no sean del sistema; escribes su id exacto
   para confirmar.
5. **Escribe**: se muestra el plan (borrar, GPT, FAT32, copiar archivos de la ISO, copiar el archivo de respuestas,
   copiar los archivos de arranque modificados). Por defecto solo se **simula**.
6. Arranca el servidor desde la memoria; el instalador lee el archivo de respuestas.

Detalles del diseño de la USB, los archivos de respuestas y la modificación del arranque:
[docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) (en inglés).

## Capturas y maquetas

### Capturas reales

Estas siete imágenes son **capturas de pantalla** de la interfaz real hechas con Xvfb y datos simulados
(descargador falso, clave de ejemplo, dispositivos falsos, escritura simulada). No han pasado por revisión visual
humana.

| | |
|---|---|
| ![captura: página de bienvenida](docs/screenshots/page-1-welcome.png) | ![captura: página de ISO](docs/screenshots/page-2-iso.png) |
| ![captura: página de identidad](docs/screenshots/page-3-identity.png) | ![captura: página de revisión](docs/screenshots/page-4-review.png) |
| ![captura: página de USB](docs/screenshots/page-5-usb.png) | ![captura: página de escritura, simulación a mitad](docs/screenshots/page-6-write.png) |

![captura: galería de widgets](docs/screenshots/widgets.png)

### Maquetas (ilustraciones, no capturas)

Dibujos SVG hechos a mano de las siete páginas del asistente, que imitan la disposición y los colores de la
interfaz. Son **maquetas / ilustraciones, no capturas de pantalla**, y muestran solo valores de ejemplo. La página
«Listo» sigue siendo un marcador de posición en el código; su maqueta muestra el contenido previsto. (Se
regeneran con `python tools/make_mockups.py`.)

| | |
|---|---|
| ![maqueta / ilustración, no es una captura: página 1 bienvenida](docs/mockups/page-1-welcome.svg) | ![maqueta / ilustración, no es una captura: página 2 ISO](docs/mockups/page-2-iso.svg) |
| ![maqueta / ilustración, no es una captura: página 3 identidad](docs/mockups/page-3-identity.svg) | ![maqueta / ilustración, no es una captura: página 4 revisión](docs/mockups/page-4-review.svg) |
| ![maqueta / ilustración, no es una captura: página 5 USB](docs/mockups/page-5-usb.svg) | ![maqueta / ilustración, no es una captura: página 6 escritura](docs/mockups/page-6-write.svg) |
| ![maqueta / ilustración, no es una captura: página 7 listo](docs/mockups/page-7-done.svg) | |

## Instalación

Necesita Python 3.8 o superior (las pruebas se ejecutaron con Python 3.13). La interfaz gráfica necesita tkinter
(en Debian/Ubuntu: `sudo apt install python3-tk`); la línea de comandos no.

```
git clone https://github.com/lordciber12/server-boot-kit.git
cd server-boot-kit
pip install .
```

Ejecútalo (instalado o directamente desde el código fuente):

```
python -m server_boot_kit            # sin argumentos: abre la interfaz gráfica
server-boot-kit --help               # la línea de comandos
```

Sin tkinter o sin pantalla, la interfaz gráfica muestra un mensaje y termina con código 2; usa la línea de comandos.

Una **escritura real necesita root (Linux) o una consola de administrador elevada (Windows)**. El programa nunca
eleva sus propios privilegios: inícialo tú, por ejemplo `sudo python3 -m server_boot_kit ...` (con el mismo
intérprete o entorno virtual donde lo instalaste) o desde un PowerShell «Ejecutar como administrador». Ejecutar la
interfaz gráfica como root puede requerir permisos de pantalla adicionales en tu escritorio (no probado); la CLI
funciona desde cualquier consola root.

## Línea de comandos

Opción global antes del subcomando: `--lang en|es`. Códigos de salida: 0 correcto, 1 nada que hacer, 2 entrada
inválida (o sin interfaz gráfica), 3 fallo de red/archivo/ISO, 4 falló la verificación, 5 rechazado por seguridad.

```
# versión, interfaz gráfica
server-boot-kit version
server-boot-kit gui

# lista las ISOs oficiales que conoce (--resolve consulta los archivos de sumas para mostrar los nombres actuales)
server-boot-kit catalog
server-boot-kit catalog --resolve

# genera archivos de respuestas: los imprime, o los escribe en una carpeta
server-boot-kit generate --distro ubuntu --hostname web01 --username admin \
    --ssh-key-file ~/.ssh/id_ed25519.pub --output-dir ./answer
server-boot-kit generate --distro rocky --hostname db01.example.com --username admin \
    --ssh-key "ssh-ed25519 AAAA... yo@portatil" \
    --address 192.0.2.10/24 --gateway 192.0.2.1 --dns 192.0.2.53
# --password-hash recibe un hash crypt ($6$...), p. ej. de `openssl passwd -6`; la interfaz gráfica crea el hash por ti
# --fully-unattended es PELIGROSO: borra un disco del servidor sin preguntar

# descarga la ISO oficial actual (HTTPS, servidores de la lista) y la verifica
server-boot-kit download --distro debian --output-dir ./isos
server-boot-kit download --distro ubuntu --output-dir ./isos \
    --fingerprint <huella-GPG-en-la-que-confias> --keyfile ./clave-del-fabricante.asc

# verifica un archivo que ya tienes
server-boot-kit verify ./ubuntu.iso --sha256 <64-digitos-hex>
server-boot-kit verify ./ubuntu.iso --checksum-file ./SHA256SUMS

# lista los discos que la herramienta ofrecería (solo lectura); --all muestra también los rechazados y por qué
server-boot-kit list-devices
server-boot-kit list-devices --all

# write: solo imprime el plan (no se ejecuta nada) ...
server-boot-kit write --iso ./ubuntu.iso --device /dev/sdX --distro ubuntu \
    --answer-dir ./answer --checksum-file ./SHA256SUMS
# ... hasta que añades --write (root/administrador y debes escribir el id exacto del dispositivo)
sudo server-boot-kit write --iso ./ubuntu.iso --device /dev/sdX --distro ubuntu \
    --answer-dir ./answer --checksum-file ./SHA256SUMS --write
```

En Windows el dispositivo se escribe como `PhysicalDriveN`. `SERVER_BOOT_KIT_SIMULATE=1` fuerza la simulación en
todas partes, incluso con `--write`.

## Cómo funciona la USB desatendida

Resumen (detalle completo en [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md), en inglés):

- **Diseño «extraer a FAT32»**: la ISO se *extrae* (no se graba como imagen en bruto) en una sola partición FAT32
  de un disco GPT (tipo partición de sistema EFI). Los archivos de más de 4 GiB no caben en FAT32; una ISO así se
  rechaza.
- **Archivo de respuestas**: se copia donde el instalador lo busca: `nocloud/user-data` + `nocloud/meta-data`
  (Ubuntu), `preseed.cfg` (Debian), `ks.cfg` (Rocky/AlmaLinux).
- **Modificación del arranque**: a las líneas del kernel de `grub.cfg` / configuraciones isolinux de la ISO se les
  añaden los parámetros que dirigen al instalador al archivo de respuestas (Ubuntu:
  `autoinstall ds=nocloud\;s=/cdrom/nocloud/`; Debian: `auto=true priority=critical file=/cdrom/preseed.cfg`;
  Rocky/Alma: `inst.ks=hd:LABEL=<etiqueta>:/ks.cfg`, y la etiqueta de la ISO en `inst.stage2=` se reescribe con la
  de la USB). Las entradas de rescate de Debian y Rocky/Alma no se tocan, la modificación es idempotente y, cuando
  se usa un archivo de respuestas, una configuración de arranque de la ISO sin línea de kernel reconocible es un
  error.

Por defecto, la instalación generada **se detiene y pregunta antes de tocar cualquier disco**.

## Modelo de seguridad

- **Id de dispositivo escrito a mano.** Antes de escribir nada debes teclear el id exacto (`/dev/sdb`,
  `PhysicalDrive1`). Sin valor por defecto, sin «sí», sin «todos». La interfaz usa un diálogo modal; la CLI, una
  pregunta.
- **Nunca el disco del sistema.** Un disco con `/`, `/boot`, `/home`, `/usr`, `/var`, swap o el medio «live» (en
  Windows: disco de arranque/sistema o unidad `C:`) nunca se ofrece ni se acepta, sean cuales sean las opciones.
- **Los discos fijos se rechazan** salvo que pases `--allow-fixed-disk` (solo CLI; la interfaz gráfica no los
  ofrece). Trata esa opción como peligrosa.
- **Simulación por defecto.** `write` imprime el plan; la interfaz empieza con la simulación ACTIVADA. La ejecución
  real necesita `--write` (o la simulación desactivada en la interfaz), root/administrador y el id escrito.
  `SERVER_BOOT_KIT_SIMULATE=1` bloquea la simulación activada.
- **Suma de comprobación obligatoria.** `write` rechaza una ISO sin suma verificada. La única forma de saltarlo es
  `--i-know-unverified` (CLI) o una casilla explícita en la interfaz gráfica. La suma demuestra que el archivo
  coincide con el archivo de sumas que usaste; solo demuestra autenticidad si ese archivo de sumas es genuino
  (para eso sirve la comprobación opcional de huella GPG).
- **Sin telemetría.** El único tráfico de red es la descarga de ISO/sumas que pides, por HTTPS a
  `releases.ubuntu.com`, `cdimage.debian.org`, `download.rockylinux.org` y `repo.almalinux.org`. Sin cuentas.
- **Qué hay en la USB.** El archivo de respuestas contiene tus **claves PÚBLICAS SSH** y, si la defines, un **HASH
  de contraseña** (no la contraseña). Las claves privadas se rechazan. Quien consiga la memoria puede leer el hash
  e intentar descifrarlo: guárdala bien y prefiere el acceso solo con claves.
- **La instalación desatendida BORRA el disco del servidor** si marcas «Instalación totalmente desatendida»
  (`--fully-unattended`): particiona y borra un disco del servidor de destino **sin preguntar**. Mantén el valor
  por defecto (**el instalador pregunta**) salvo que la máquina de destino no contenga nada que necesites. La
  elección del disco en ese modo es de mejor esfuerzo.
- **Escribir la memoria la borra.** Todo lo que haya en el dispositivo USB elegido se destruye.

Informes de seguridad: [SECURITY.md](SECURITY.md).

## Verificado vs NO verificado

**Verificado** (en el entorno de desarrollo: Python 3.13, Tk 8.6, Linux):

- Pruebas unitarias, ejecutadas en **simulación** (JSON falso de `lsblk`/PowerShell, ejecutores de comandos
  falsos, imágenes ISO construidas por el propio código de pruebas, un servidor HTTP local de pruebas, archivos de
  sumas de prueba).
- Una prueba de humo de la interfaz gráfica bajo **xvfb** (`xvfb-run`), incluidas las capturas de arriba.

**NO verificado**:

- Escribir una **USB real**.
- Instalar un **servidor real** desde la memoria, o cualquier arranque real.
- Un equipo **Windows real**.
- **ISOs reales** (el lector de ISO se prueba con imágenes que construyen las propias pruebas).
- **Descargas reales por red** (las URL y los nombres de archivo del catálogo no se han comprobado contra los
  sitios reales).
- **Python 3.8** (el mínimo declarado; el código está escrito para él, pero no se ha ejecutado en esa versión).
- Una **revisión visual humana** de la interfaz, las capturas y las maquetas.
- **CI**: no hay ningún flujo de trabajo activo en el repositorio (ver [Nota sobre CI](#nota-sobre-ci)).

## Trabajos previos / por qué existe

Comprobado el 30 de diciembre de 2026 por el mantenedor (no se ha vuelto a verificar; se agradecen correcciones):

- **Rufus**, **balenaEtcher** y **Ventoy** escriben o arrancan imágenes; no generan archivos de respuestas de
  instalación desatendida para servidores Linux.
- El complemento `auto_install` de **Ventoy** puede pasar un archivo kickstart/preseed/cloud-init a una ISO, pero
  ese archivo hay que escribirlo a mano y no hay asistente. **Si quieres una sola memoria con muchas ISOs, Ventoy
  es mejor herramienta**; Server Boot Kit hace una ISO por memoria.
- **ubuntu-autoinstall-iso-generator**, **pxeless** y el generador de **covertsh** son scripts bash solo para
  Ubuntu, sin comprobaciones de seguridad de USB ni interfaz gráfica.
- **rtulke/isobuilder** es un constructor de ISOs por línea de comandos.
- **fjacquet/linux-generators** es un formulario web que genera archivos Kickstart.

Lo que añade Server Boot Kit: un único asistente que cubre verificación, archivo de respuestas, modificación del
arranque y escritura segura en USB para cuatro distribuciones de servidor, desde equipos Windows y Linux.

## Hoja de ruta

Aún no implementado; ideas sin orden concreto:

- Fedora Server
- openSUSE (AutoYaST)
- Proxmox
- TrueNAS
- Windows Server
- Una página «Listo» real (hoy es un marcador de posición) y verificación en hardware real

## Contribuir

Se agradecen incidencias y pull requests: ver [CONTRIBUTING.md](CONTRIBUTING.md) (en inglés). Ejecuta las pruebas
con `python -m unittest discover -s tests -t .` (y bajo `xvfb-run -a` para las pruebas gráficas). Notas de versión:
[CHANGELOG.md](CHANGELOG.md).

## Apoya el proyecto

Server Boot Kit es libre y de licencia MIT. Si te ahorra tiempo puedes apoyarlo; estos enlaces **aún no están
configurados**, el propietario debe completarlos:

- GitHub Sponsors: **TODO** (enlace que añadirá el propietario)
- Ko-fi: **TODO** (enlace que añadirá el propietario)
- PayPal: **TODO** (enlace que añadirá el propietario)

Hay una plantilla para el botón «Sponsor» de GitHub en [ci/FUNDING.yml.example](ci/FUNDING.yml.example). En este
flujo `.github/` está protegido, así que el propietario debe copiarla a `.github/FUNDING.yml` y poner las cuentas
reales.

## Nota sobre CI

Hay una plantilla de flujo de pruebas en [ci/github-workflows/tests.yml](ci/github-workflows/tests.yml). **No está
activa**: el propietario debe copiarla a `.github/workflows/tests.yml`. Hasta entonces no se ejecuta ningún CI.

## Empaquetado

`pip install .` compila desde `pyproject.toml`. `python tools/build_release.py` crea un zip de versión y un archivo
`SHA256SUMS` en `dist/`. Hay una receta opcional y sin probar de PyInstaller en
[docs/PACKAGING.md](docs/PACKAGING.md).

## Licencia

MIT, copyright (c) 2026 Anthony Atencio / ElementX Corporation. Ver [LICENSE](LICENSE).
