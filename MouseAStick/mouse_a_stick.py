"""
Mouse -> stick derecho (mando virtual Xbox 360) con la mira anclada al centro.
Pensado para jugar con PCSX2 en Windows.

Requisitos:
  1) Instalar ViGEmBus: https://github.com/nefarius/ViGEmBus/releases
  2) pip install vgamepad

Teclas (globales):
  F8   -> activar / desactivar el joystick virtual (ancla la mira al centro)
  F9   -> bajar sensibilidad
  F10  -> subir sensibilidad
  F12  -> salir

Mientras esta activo:
  Mover el mouse  -> stick derecho
  Clic izquierdo  -> R2 (disparar)
  Clic derecho    -> L2 (apuntar)
"""

import ctypes
import ctypes.wintypes as wt
import time

import vgamepad as vg

# ---------------- CONFIGURACION ----------------
SENSIBILIDAD = 0.08      # fuerza del stick por pixel de movimiento por ciclo
PASO_SENS = 0.01         # cuanto cambia F9 / F10
ZONA_MUERTA_JUEGO = 0.12 # compensa la zona muerta del juego (0 = sin compensar)
SUAVIZADO = 0.0          # 0 = sin suavizado, 0.5 = bastante suave (max 0.9)
SOLO_EN_VENTANA = "PCSX2"  # solo actua si la ventana activa contiene este texto
                           # ("" = actua en cualquier ventana)
INVERTIR_Y = False       # True para invertir el eje vertical
ESPERA = 0.002           # segundos entre ciclos (2 ms)
# ------------------------------------------------

user32 = ctypes.windll.user32

VK_F8, VK_F9, VK_F10, VK_F12 = 0x77, 0x78, 0x79, 0x7B
VK_LBUTTON, VK_RBUTTON = 0x01, 0x02


def tecla_abajo(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def posicion_cursor():
    p = wt.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def ventana_activa():
    """Devuelve (titulo, centro_x, centro_y) de la ventana en primer plano."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", None, None
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)

    # Centro del area cliente (sin bordes ni barra de titulo)
    rect = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    centro = wt.POINT((rect.right - rect.left) // 2, (rect.bottom - rect.top) // 2)
    user32.ClientToScreen(hwnd, ctypes.byref(centro))
    return buf.value, centro.x, centro.y


def limitar(v, minimo=-1.0, maximo=1.0):
    return max(minimo, min(maximo, v))


def con_zona_muerta(v):
    """Salta la zona muerta del juego para que movimientos pequenos tambien registren."""
    if v == 0:
        return 0.0
    signo = 1.0 if v > 0 else -1.0
    return limitar(signo * (ZONA_MUERTA_JUEGO + abs(v) * (1 - ZONA_MUERTA_JUEGO)))


def main():
    global SENSIBILIDAD
    pad = vg.VX360Gamepad()
    pad.update()

    activo = False
    prev = {VK_F8: False, VK_F9: False, VK_F10: False}
    suave_x = suave_y = 0.0
    clic_izq = clic_der = False

    print(__doc__)
    print(f"Sensibilidad actual: {SENSIBILIDAD:.2f}")
    print("Inactivo. Pulsa F8 para activar.")

    try:
        while True:
            # --- Teclas de control (deteccion de flanco) ---
            ahora = {k: tecla_abajo(k) for k in prev}

            if ahora[VK_F8] and not prev[VK_F8]:
                activo = not activo
                suave_x = suave_y = 0.0
                if not activo:
                    pad.right_joystick_float(0.0, 0.0)
                    pad.left_trigger(0)
                    pad.right_trigger(0)
                    pad.update()
                    clic_izq = clic_der = False
                print("ACTIVO (mira anclada al centro)" if activo else "INACTIVO")

            if ahora[VK_F9] and not prev[VK_F9]:
                SENSIBILIDAD = max(0.01, SENSIBILIDAD - PASO_SENS)
                print(f"Sensibilidad: {SENSIBILIDAD:.2f}")
            if ahora[VK_F10] and not prev[VK_F10]:
                SENSIBILIDAD += PASO_SENS
                print(f"Sensibilidad: {SENSIBILIDAD:.2f}")

            prev = ahora

            if tecla_abajo(VK_F12):
                break

            # --- Logica del stick ---
            if activo:
                titulo, cx, cy = ventana_activa()
                en_juego = cx is not None and (
                    SOLO_EN_VENTANA == "" or SOLO_EN_VENTANA.lower() in titulo.lower()
                )

                if en_juego:
                    x, y = posicion_cursor()
                    dx, dy = x - cx, y - cy

                    # Ancla la mira: devuelve el cursor al centro en cada ciclo
                    user32.SetCursorPos(cx, cy)

                    objetivo_x = limitar(dx * SENSIBILIDAD)
                    objetivo_y = limitar(dy * SENSIBILIDAD)
                    if not INVERTIR_Y:
                        objetivo_y = -objetivo_y  # arriba del mouse = arriba del stick

                    suave_x = suave_x * SUAVIZADO + objetivo_x * (1 - SUAVIZADO)
                    suave_y = suave_y * SUAVIZADO + objetivo_y * (1 - SUAVIZADO)

                    pad.right_joystick_float(
                        con_zona_muerta(suave_x), con_zona_muerta(suave_y)
                    )

                    # Botones del mouse -> gatillos
                    izq, der = tecla_abajo(VK_LBUTTON), tecla_abajo(VK_RBUTTON)
                    if izq != clic_izq:
                        pad.right_trigger(255 if izq else 0)
                        clic_izq = izq
                    if der != clic_der:
                        pad.left_trigger(255 if der else 0)
                        clic_der = der

                    pad.update()
                else:
                    # Ventana equivocada: liberar stick y gatillos para evitar
                    # que un boton quede pulsado al cambiar de ventana.
                    pad.right_joystick_float(0.0, 0.0)
                    pad.left_trigger(0)
                    pad.right_trigger(0)
                    clic_izq = clic_der = False
                    pad.update()

            time.sleep(ESPERA)

    finally:
        pad.right_joystick_float(0.0, 0.0)
        pad.left_trigger(0)
        pad.right_trigger(0)
        pad.update()
        print("Saliendo.")


if __name__ == "__main__":
    main()
