"""Reporte de ventas: una fila por venta, con su total."""
from reportes.datos import VENTAS


def generar_reporte(ventas=None):
    filas = []
    for venta in VENTAS if ventas is None else ventas:
        filas.append({
            "fecha": venta["fecha"],
            "cliente": venta["cliente"],
            "producto": venta["producto"],
            "unidades": venta["unidades"],
            "total": round(venta["unidades"] * venta["precio"], 2),
        })
    return filas


def total_general(filas):
    return round(sum(fila["total"] for fila in filas), 2)


def filtrar_por_cliente(filas, cliente):
    """Filas de un solo cliente, sin distinguir mayúsculas."""
    if not cliente or not cliente.strip():
        raise ValueError("El cliente no puede estar vacío")
    buscado = cliente.strip().lower()
    elegidas = [fila for fila in filas if fila["cliente"].lower() == buscado]
    print(f"filtrar_por_cliente: {len(elegidas)} de {len(filas)} filas")
    return elegidas
