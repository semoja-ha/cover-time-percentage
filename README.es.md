# Cover Time Percentage — porcentaje por tiempo para persianas Tuya y toldos por radio (RF)

[Read in English](README.md)

Da porcentaje (0–100 %) a las persianas con interruptor **Tuya / Smart Life** y a los **toldos por radio (RF)**, por ejemplo con un mando Broadlink, que solo saben subir, bajar y parar. Calcula la posición por tiempo, puede usar un sensor de puerta abajo (o en la posición de recogido del toldo) y trae su propia tarjeta con calibración guiada.

![La tarjeta con persianas al 25 % y al 50 %, y un paso de la calibración guiada](https://raw.githubusercontent.com/semoja-ha/cover-time-percentage/main/images/card_es.png)

*Izquierda y centro: la tarjeta con una persiana al 25 % y otra al 50 %. La barra y los botones de 25/50/75/100 % la llevan a esa posición; Subir, Parar, Bajar y Rendijas (lamas entreabiertas) funcionan como siempre. Derecha: un paso de la calibración guiada.*

> **Estado: versión 0.2.0.** Funciona desde diciembre de 2026 en cinco persianas reales de una casa, todas con el mismo tipo de interruptor Tuya. Medidas con metro: dentro de ±2 puntos, subiendo y bajando. Otros interruptores de Tuya pueden avisar de otra forma: se agradecen las pruebas. **Los toldos por radio son nuevos en la 0.2.0**: funcionan desde el 21 de diciembre de 2026 en dos toldos con un Broadlink RM4 pro, cada uno con sensor de recogido; las primeras comprobaciones dan unos ±4 puntos.

## Qué la hace distinta

- **Sin abrir ni reprogramar el interruptor:** trabaja sobre la persiana que ya crea la integración oficial de Tuya.
- **Usa la hora que manda Tuya** en cada aviso de subir, bajar o parar, así que también sigue lo que se hace desde la pared o Smart Life.
- **Distingue quién da la orden:** sus órdenes y las de Home Assistant (automatizaciones, Alexa, grupos, otras tarjetas) se toman tal cual; las de fuera (pared, Smart Life, escenas de Tuya) se corrigen con el retraso de la pared.
- **Imita la persiana real:** las lamas se separan antes de despegar, y el rollo engorda y arriba sube más deprisa (la "curva").
- **Sensor de abajo opcional:** cualquier sensor binario la pone a cero en el momento justo en que toca abajo.
- **Calibración guiada desde la tarjeta:** unos 5 minutos con el móvil y un metro.
- **Tarjeta propia:** dibujo de la persiana con lamas, botones de porcentaje y puntos de sensores. No hay que añadir recursos. Sale en español o en inglés, según el idioma de cada usuario.

### Toldos y otras persianas por radio (RF)

![La tarjeta del toldo al 60 % y recogido, y un paso de su calibración](https://raw.githubusercontent.com/semoja-ha/cover-time-percentage/main/images/toldo_es.png)

*Izquierda y centro: un toldo al 60 % y otro recogido (el punto verde es el sensor de recogido). Sacar, Parar y Recoger en lugar de Subir, Parar, Bajar y Rendijas. Derecha: el paso 2 de su calibración en tres pasos.*

Desde la 0.2.0 también funciona sobre **cualquier otra persiana**, por ejemplo una [persiana de plantilla](https://www.home-assistant.io/integrations/template/) cuyas acciones de abrir, cerrar y parar lanzan scripts que mandan los códigos de radio con un Broadlink. Nadie confirma esos movimientos, así que:

- **Da por hecha cada orden** desde que se manda, también las que las automatizaciones mandan directamente a esa persiana.
- **Nunca manda "parar" a un motor que puede estar quieto**, ni en los topes: en algunos motores de radio, parar estando quieto lo lleva a una posición guardada.
- **Con sensor de recogido nota las órdenes de radio perdidas:** si al sacarlo el sensor no se suelta, o al recogerlo no llega a él, repite la orden una vez.
- **Tipo toldo:** sin lamas ni botón de rendijas; la tarjeta pone Sacar, Parar y Recoger y dibuja el toldo de lado. La calibración tiene tres pasos y, con sensor, mide también lo que se mueve el toldo antes de soltarse el sensor.

## Qué hace falta

- Home Assistant **2026.12** o posterior (probada en la 2026.12.2).
- Para persianas: la integración oficial **Tuya**, con la persiana ya añadida. Para toldos por radio: una persiana que mande las órdenes, como una de plantilla que lance tus scripts del Broadlink.
- Un motor con **topes propios**: que se pare solo arriba y abajo.
- En Smart Life, el **tiempo del interruptor 2 o 3 s mayor** que el recorrido completo, con las lamas. Si corta antes, no llega arriba.
- Opcional, un **sensor de puerta abajo**: el imán en la barra de abajo de la persiana y el sensor en el marco o la guía, a menos de 1-1,5 cm cuando está cerrada. Que cambie justo cuando la barra toca abajo.

## Instalar

[![Abre tu Home Assistant y este repositorio dentro de HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=semoja-ha&repository=cover-time-percentage&category=integration)

**Con HACS (repositorio personalizado):** HACS → tres puntos → *Repositorios personalizados* → añade `https://github.com/semoja-ha/cover-time-percentage` como *Integración* → instala **Persiana por tiempo** → reinicia Home Assistant.

**A mano:** copia `custom_components/persiana_tiempo` dentro de `/config/custom_components/` y reinicia Home Assistant.

Después:

1. **Ajustes → Dispositivos y servicios → Añadir integración → Persiana por tiempo.**
2. Ponle un nombre distinto del original, elige **Persiana** o **Toldo**, la persiana que manda las órdenes (la de Tuya, o la de plantilla del toldo) y, si lo hay, el sensor de abajo o de recogido.
3. Recarga la página y añade la tarjeta **Persiana por tiempo** a tu panel.

Para otra persiana, repite desde el paso 1, sin reiniciar.

## La tarjeta

```yaml
type: custom:persiana-tiempo-card
entity: cover.persiana_salon
name: Persiana salón                               # opcional
sensor_medio: binary_sensor.persiana_medio_contact # opcional: dibuja un punto
altura_medio: 50                                   # opcional: % donde está ese sensor
```

El sensor del medio solo se dibuja: todavía no corrige la posición.

## Calibrar

Ponte delante de la persiana con el móvil y un metro, y pulsa **Calibrar la persiana** en la tarjeta. Siete pasos:

1. La baja del todo.
2. Sube: pulsas cuando despega.
3. Pulsas cuando llega arriba.
4. Baja: pulsas cuando toca abajo.
5. Pulsas cuando queda cerrada.
6. Sube hacia la mitad y escribes los centímetros (se puede saltar; sirve para la curva).
7. Pulsas a la vez el interruptor de la pared y la tarjeta (se puede saltar; sirve para el retraso de la pared, que por defecto es 0,16 s).

Con sensor de abajo, los pasos 2 y 4 se marcan solos. **Parar y cancelar** la detiene en cualquier momento y conserva la calibración anterior.

**Un toldo** tiene tres pasos: recogerlo del todo, sacarlo del todo (pulsas cuando el motor se para) y recogerlo otra vez (pulsas cuando queda recogido; con sensor de recogido se marca solo). Por radio no hay paso de la pared.

## Comprobar con un metro

Con la persiana cerrada, pide 25, 50, 75 y 100 % y mide cada vez. Luego pide 50 % desde arriba para comprobar la bajada. Hasta ±2 puntos es normal. Si el error crece cuanto más sube, la subida está medida larga: acórtala en **Configurar**.

## Precisión

- Cada vez que llega arriba o abajo del todo, se pone a cero. Con sensor de abajo, en el momento justo.
- Entre medias se acumula un error pequeño. Si notas que se va, súbela o bájala del todo una vez.
- En **Configurar** puedes activar **Recalibrar sola tras varios movimientos**: pasa antes por un extremo y luego va al porcentaje.
- Los cambios de menos de unos 5 puntos no salen finos: el motor tarda en arrancar y en parar.
- Si la mueven con Home Assistant apagado y no hay sensor, no se entera. Súbela o bájala del todo una vez.

## Consejos

- Una automatización que pare la persiana en la mitad **no debe actuar** mientras el complemento la lleva a un porcentaje o la calibra: comprueba que los atributos `destino` y `calibracion` de la persiana estén vacíos.
- Las escenas de Tuya que bajan "unos segundos" no dejan siempre la persiana a la misma altura. Mejor un script que ponga un porcentaje.
- Para mover varias a la vez, crea un **grupo de persianas** de Home Assistant.

## Alexa

Si Alexa está conectada a Home Assistant, di "Alexa, descubre mis dispositivos" y luego "Alexa, pon *nombre* al 50 %". Usa un nombre distinto al de Smart Life. Si cambias un nombre, vuelve a descubrir y borra el antiguo en la app de Alexa.

## Actualizar y quitar

- **Actualizar:** sustituye la carpeta (o actualiza desde HACS) y reinicia. La calibración no se pierde: va guardada con cada persiana.
- **Quitar:** borra cada persiana en **Dispositivos y servicios**, quita las tarjetas, borra la carpeta y reinicia. La persiana de Tuya no se modifica.

## Pruebas

`pruebas/` tiene un simulador con 64 comprobaciones (persianas con Tuya, y toldos y persianas por radio, con órdenes perdidas) que ejecuta el código real en el navegador con Pyodide. En Windows, ejecuta `pruebas/servidor.ps1` y abre `http://localhost:8768`. Necesita internet para cargar Pyodide.

## Cambios

- **0.2.0:** toldos y cualquier persiana por radio (RF), sin confirmación: tipo toldo, calibración en tres pasos, órdenes de radio perdidas repetidas con sensor de recogido, y tarjeta con Sacar / Recoger y dibujo de toldo.
- **0.1.3:** tarjeta, calibración y mensajes de error también en inglés.
- **0.1.2:** el retraso de la pared viene por defecto en 0,16 s en lugar de 2,3 s.
- **0.1.1:** las órdenes de Home Assistant ya no se tratan como si vinieran de la pared.
- **0.1.0:** primera versión.

## Licencia

[MIT](LICENSE)
