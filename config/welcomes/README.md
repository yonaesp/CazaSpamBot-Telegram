# Mensajes de bienvenida personalizables

El bot manda un saludo simpático a los perfiles que entran y parecen legítimos
(cuenta antigua, con foto, nombre normal). Esos saludos se editan aquí, en
archivos de texto. **No hace falta tocar código.**

## Formato

- **Una frase por línea.**
- Líneas vacías y las que empiezan por `#` se ignoran (son comentarios).
- Usa `{name}` donde quieras que aparezca el nombre del usuario.
- Debajo de cada saludo, el bot añade siempre un pie fijo con las normas.

Ejemplo:

```
# Mi grupo de fotografía
📷 Bienvenido/a {name}. Aquí se habla de diafragmas a las 3 AM.
🎞️ {name}, otro adicto al revelado. Bienvenido/a.
```

## Qué archivo se usa para cada grupo

Para un mensaje que entra en el chat con id `-100123456789`, el bot busca por orden:

1. `config/welcomes/-100123456789.12-01_01-06.txt` → saludos de ese grupo entre dos fechas
2. `config/welcomes/-100123456789.txt`  → saludos SOLO de ese grupo (temáticos)
3. `config/welcomes/generic.<idioma>.txt` → genérico de tu idioma (`generic.en.txt`)
4. `config/welcomes/generic.txt`        → saludo genérico (este se versiona)
5. dos frases por defecto incluidas en el código (último recurso)

Así cada grupo puede tener su propia personalidad. Para saber el chat_id de un
grupo, añade @getidsbot o @RawDataBot al grupo.

Los cambios valen al instante, sin reiniciar el bot.

## Frases para unas fechas (Navidad, Halloween…)

Pon las fechas en el nombre, mes y día, las dos incluidas:
`-100123456789.12-01_01-06.txt` vale del 1 de diciembre al 6 de enero. Mientras
dura, sustituye a las frases normales del grupo. Al acabar vuelven solas, y al
año siguiente se repite.

Hay fiestas que cambian de día cada año. Escribe su nombre y el bot calcula la fecha:

| Nombre | Qué día es |
|---|---|
| `pascua` | Domingo de Resurrección |
| `anochino` | Año Nuevo chino (hasta 2050) |
| `madre` | Día de la Madre en España, el primer domingo de mayo |
| `blackfriday` | Black Friday |

Puedes sumar o restar días:

- `-100123456789.pascua-7_pascua.txt` → Semana Santa, de Domingo de Ramos a Resurrección
- `-100123456789.pascua-50_pascua-47.txt` → Carnaval, de sábado a martes
- `-100123456789.blackfriday_blackfriday+3.txt` → hasta el Cyber Monday

Para un solo día, repite la fecha: `-100123456789.02-14_02-14.txt`. Si un día valen
varios archivos, gana el que dura menos: San Valentín le gana a Carnaval, y la
Nochevieja a la Navidad. Un nombre que el bot no entiende no se usa, y lo dice en el log.

## Texto propio alrededor del saludo

`config/welcomes/-100123456789.plantilla.txt` cambia el mensaje entero de ese
grupo. Escríbelo en el HTML de Telegram y pon `{saludo}` donde va la frase:

```
📌 <a href="https://t.me/migrupo/2"><b>Empieza por el mensaje anclado</b></a>: ahí están las normas.

{saludo}

🌐 <a href="https://example.com">Nuestra web</a>
```

- Sustituye al pie de las normas y a los botones de ese mensaje. Los botones
  siguen en el de «Soy humano».
- La bienvenida y el mensaje de «Soy humano» de ese grupo llegan sin sonido.
- Si falta `{saludo}` o queda una etiqueta sin cerrar, sale la bienvenida de
  siempre y el bot lo dice en el log.

## Cuánto se queda en el grupo

Se elige en `/config` ▸ Bienvenida ▸ «verificación correcta»: de 5 minutos a 3
horas, o nunca. Si dura más de 15 minutos y llega otra bienvenida sin que nadie
haya escrito en medio, la anterior se borra en cuanto cumple 15 minutos.

## Importante

- Los archivos por grupo (los que empiezan por su `chat_id`) están en `.gitignore`: cada quien
  pone los suyos sin subirlos al repo. El repo solo trae `generic.txt` de ejemplo.
- Para **desactivar** del todo los saludos simpáticos: pon
  `FRIENDLY_WELCOMES_ENABLED=false` en tu `.env`. (Los usuarios legítimos
  seguirán entrando sin verificación; simplemente no se publica el saludo.)
- También puedes fijar un welcome fijo por grupo desde Telegram con `/setwelcome`.
