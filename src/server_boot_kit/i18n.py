"""Spanish/English string table.  Every key must exist in both languages."""

LANGS = ("en", "es")
DEFAULT_LANG = "en"

STRINGS = {
    "en": {
        "app.name": "Server Boot Kit",
        "cli.version": "Server Boot Kit {version}",
        "cli.generate.wrote": "Wrote {path}",
        "cli.generate.keyfile": "Cannot read SSH key file {path}: {reason}",
        "cli.generate.no_files": "Nothing to write.",
        "err.hostname.empty": "Hostname must not be empty.",
        "err.hostname.too_long": "Hostname is longer than 253 characters.",
        "err.hostname.label": "Invalid hostname label '{label}': use 1-63 letters, digits or hyphens, not starting or ending with a hyphen.",
        "err.username.invalid": "Invalid username '{value}': use lowercase letters, digits, '_' or '-', starting with a letter or '_', max 32 characters.",
        "err.username.reserved": "The username '{value}' is reserved; choose a normal admin user name.",
        "err.ssh.empty": "SSH public key is empty.",
        "err.ssh.private_key": "This looks like a PRIVATE key. Never paste a private key here: use the PUBLIC key (the .pub file, e.g. starting with 'ssh-ed25519').",
        "err.ssh.multiline": "An SSH public key must be a single line.",
        "err.ssh.format": "Not a valid SSH public key: expected '<type> <base64> [comment]'.",
        "err.ssh.type": "Unsupported SSH key type '{type}'.",
        "err.ssh.data": "The SSH public key data is corrupt or does not match its declared type.",
        "err.ip.invalid": "Invalid IP address '{value}'.",
        "err.cidr.invalid": "Invalid address '{value}': expected CIDR notation such as 192.168.1.10/24.",
        "err.dns.empty": "DNS server list is empty.",
        "err.timezone.invalid": "Invalid timezone name '{value}': expected e.g. 'Europe/Madrid' or 'UTC'.",
        "err.keyboard.invalid": "Invalid keyboard layout '{value}': expected e.g. 'us', 'es', 'latam'.",
        "err.locale.invalid": "Invalid locale '{value}': expected e.g. 'en_US.UTF-8'.",
        "err.hash.invalid": "That does not look like a crypt password hash ($6$..., $5$... or $y$...). Never put a plaintext password here.",
        "err.config.no_access": "Provide at least one SSH public key or a password hash, otherwise nobody could log in.",
        "err.network.static_missing": "Static network needs an address (CIDR) and a gateway.",
        "err.network.family_mismatch": "Gateway and address must use the same IP version.",
        "err.network.gateway_outside": "Gateway {gateway} is not inside the network {network}.",
        "err.network.ipv6_unsupported": "Static IPv6 is not supported for {distro} in this version.",
        "err.network.mode": "Network mode must be 'dhcp' or 'static'.",
        "err.fatlabel.invalid": "Invalid FAT label '{value}': use 1-11 characters from A-Z, 0-9, '_' or '-'.",
        "err.distro.unknown": "Unknown distribution '{value}'.",
    },
    "es": {
        "app.name": "Server Boot Kit",
        "cli.version": "Server Boot Kit {version}",
        "cli.generate.wrote": "Escrito {path}",
        "cli.generate.keyfile": "No se puede leer el archivo de clave SSH {path}: {reason}",
        "cli.generate.no_files": "No hay nada que escribir.",
        "err.hostname.empty": "El nombre de host no puede estar vacío.",
        "err.hostname.too_long": "El nombre de host supera los 253 caracteres.",
        "err.hostname.label": "Etiqueta de host no válida '{label}': use de 1 a 63 letras, dígitos o guiones, sin empezar ni terminar en guion.",
        "err.username.invalid": "Nombre de usuario no válido '{value}': use minúsculas, dígitos, '_' o '-', empezando por letra o '_', máximo 32 caracteres.",
        "err.username.reserved": "El nombre de usuario '{value}' está reservado; elija un nombre de administrador normal.",
        "err.ssh.empty": "La clave pública SSH está vacía.",
        "err.ssh.private_key": "Esto parece una clave PRIVADA. Nunca pegue una clave privada aquí: use la clave PÚBLICA (el archivo .pub, que empieza por ejemplo con 'ssh-ed25519').",
        "err.ssh.multiline": "Una clave pública SSH debe ocupar una sola línea.",
        "err.ssh.format": "Clave pública SSH no válida: se esperaba '<tipo> <base64> [comentario]'.",
        "err.ssh.type": "Tipo de clave SSH no admitido '{type}'.",
        "err.ssh.data": "Los datos de la clave pública SSH están dañados o no coinciden con su tipo.",
        "err.ip.invalid": "Dirección IP no válida '{value}'.",
        "err.cidr.invalid": "Dirección no válida '{value}': se esperaba notación CIDR como 192.168.1.10/24.",
        "err.dns.empty": "La lista de servidores DNS está vacía.",
        "err.timezone.invalid": "Nombre de zona horaria no válido '{value}': se esperaba p. ej. 'Europe/Madrid' o 'UTC'.",
        "err.keyboard.invalid": "Distribución de teclado no válida '{value}': se esperaba p. ej. 'us', 'es', 'latam'.",
        "err.locale.invalid": "Configuración regional no válida '{value}': se esperaba p. ej. 'es_ES.UTF-8'.",
        "err.hash.invalid": "Eso no parece un hash crypt de contraseña ($6$..., $5$... o $y$...). Nunca ponga una contraseña en texto plano aquí.",
        "err.config.no_access": "Indique al menos una clave pública SSH o un hash de contraseña; si no, nadie podría iniciar sesión.",
        "err.network.static_missing": "La red estática necesita una dirección (CIDR) y una puerta de enlace.",
        "err.network.family_mismatch": "La puerta de enlace y la dirección deben usar la misma versión de IP.",
        "err.network.gateway_outside": "La puerta de enlace {gateway} no está dentro de la red {network}.",
        "err.network.ipv6_unsupported": "IPv6 estática no está soportada para {distro} en esta versión.",
        "err.network.mode": "El modo de red debe ser 'dhcp' o 'static'.",
        "err.fatlabel.invalid": "Etiqueta FAT no válida '{value}': use de 1 a 11 caracteres entre A-Z, 0-9, '_' o '-'.",
        "err.distro.unknown": "Distribución desconocida '{value}'.",
    },
}


def t(key, lang=DEFAULT_LANG, **params):
    """Translate ``key``; falls back to English, then to the key itself."""
    table = STRINGS.get(lang) or STRINGS[DEFAULT_LANG]
    text = table.get(key)
    if text is None:
        text = STRINGS[DEFAULT_LANG].get(key, key)
    return text.format(**params) if params else text
