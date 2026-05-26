from flask import Flask, request, jsonify
from datetime import datetime, date
from supabase_client import get_supabase_client

# Inicialización de la aplicación Flask y del cliente Supabase
app = Flask(__name__)
supabase = get_supabase_client()

# -------------------- HELPER --------------------
# Esta función es un "atajo" para evitar repetir código en las rutas de DELETE
def soft_delete(table: str, record_id: int) -> dict:
    """Marca un registro como inactivo (baja lógica)."""
    # Usamos .update para cambiar el campo activo a False, filtrando por el ID
    result = supabase.table(table).update({"activo": False}).eq("id", record_id).execute()
    # Retornamos el dato modificado si la operación fue exitosa
    return result.data[0] if result.data else None

# -------------------- ENDPOINTS COMPRAS --------------------
@app.route('/compras', methods=['POST'])
def registrar_compra():
    """Registrar una compra (salida de efectivo)."""
    # Obtenemos los datos enviados por el usuario en formato JSON
    data = request.get_json()
    
    # Validación básica: aseguramos que el monto exista
    if 'monto' not in data:
        return jsonify({"error": "Faltan campos requeridos: monto"}), 400

    # Preparamos el diccionario para insertar en Supabase
    nueva_compra = {
        "monto": float(data['monto']),
        "descripcion": data.get('descripcion', ''),
        "fecha": data.get('fecha', datetime.now().isoformat()), # Si no hay fecha, usa la de hoy
        "activo": True
    }
    # .insert() comunica con la tabla de la base de datos
    result = supabase.table("compras").insert(nueva_compra).execute()
    return jsonify(result.data[0]), 201

@app.route('/compras/<int:id>', methods=['PUT'])
def editar_compra(id):
    """Editar una compra existente."""
    data = request.get_json()
    # Filtramos solo los campos permitidos para evitar errores de seguridad o datos basura
    actualizacion = {k: v for k, v in data.items() if k in ['monto', 'descripcion', 'fecha']}

    if not actualizacion:
        return jsonify({"error": "No hay campos válidos para actualizar"}), 400

    # .update() busca el registro por su ID y aplica solo los cambios
    result = supabase.table("compras").update(actualizacion).eq("id", id).eq("activo", True).execute()
    if not result.data:
        return jsonify({"error": "Compra no encontrada o ya eliminada"}), 404
    return jsonify(result.data[0])

@app.route('/compras/<int:id>/baja', methods=['DELETE'])
def dar_baja_compra(id):
    """Baja lógica de una compra usando nuestra función helper."""
    compra = soft_delete("compras", id)
    if not compra:
        return jsonify({"error": "Compra no encontrada"}), 404
    return jsonify({"message": "Compra dada de baja", "compra": compra})

# -------------------- ENDPOINTS VENTAS --------------------
# La lógica de ventas es idéntica a compras, solo cambia la tabla objetivo ('ventas')
@app.route('/ventas', methods=['POST'])
def registrar_venta():
    data = request.get_json()
    if 'monto' not in data:
        return jsonify({"error": "Falta el campo monto"}), 400

    nueva_venta = {
        "monto": float(data['monto']),
        "descripcion": data.get('descripcion', ''),
        "fecha": data.get('fecha', datetime.now().isoformat()),
        "activo": True
    }
    result = supabase.table("ventas").insert(nueva_venta).execute()
    return jsonify(result.data[0]), 201

@app.route('/ventas/<int:id>', methods=['PUT'])
def editar_venta(id):
    data = request.get_json()
    actualizacion = {k: v for k, v in data.items() if k in ['monto', 'descripcion', 'fecha']}
    if not actualizacion:
        return jsonify({"error": "No hay campos válidos para actualizar"}), 400

    result = supabase.table("ventas").update(actualizacion).eq("id", id).eq("activo", True).execute()
    if not result.data:
        return jsonify({"error": "Venta no encontrada o ya eliminada"}), 404
    return jsonify(result.data[0])

@app.route('/ventas/<int:id>/baja', methods=['DELETE'])
def dar_baja_venta(id):
    venta = soft_delete("ventas", id)
    if not venta:
        return jsonify({"error": "Venta no encontrada"}), 404
    return jsonify({"message": "Venta dada de baja", "venta": venta})

# -------------------- REPORTES --------------------
@app.route('/reporte', methods=['GET'])
def reporte_ingresos_salidas():
    # Obtenemos las fechas del query string (?fecha=... o ?fecha_inicio=...)
    fecha_str = request.args.get('fecha')
    fecha_inicio = request.args.get('fecha_inicio')
    fecha_fin = request.args.get('fecha_fin')

    # Lógica de construcción de rangos temporales
    if fecha_str:
        dia = date.fromisoformat(fecha_str)
        inicio = datetime.combine(dia, datetime.min.time()).isoformat()
        fin = datetime.combine(dia, datetime.max.time()).isoformat()
    elif fecha_inicio and fecha_fin:
        inicio = datetime.combine(date.fromisoformat(fecha_inicio), datetime.min.time()).isoformat()
        fin = datetime.combine(date.fromisoformat(fecha_fin), datetime.max.time()).isoformat()
    else:
        hoy = date.today()
        inicio = datetime.combine(hoy, datetime.min.time()).isoformat()
        fin = datetime.combine(hoy, datetime.max.time()).isoformat()

    # .gte (Greater Than or Equal) y .lte (Less Than or Equal) filtran el rango de fechas
    ventas_res = supabase.table("ventas").select("monto").eq("activo", True).gte("fecha", inicio).lte("fecha", fin).execute()
    compras_res = supabase.table("compras").select("monto").eq("activo", True).gte("fecha", inicio).lte("fecha", fin).execute()

    # Cálculo final: suma de montos obtenidos de las consultas
    total_ingresos = sum(float(v['monto']) for v in ventas_res.data) if ventas_res.data else 0
    total_salidas = sum(float(c['monto']) for c in compras_res.data) if compras_res.data else 0
    
    return jsonify({
        "periodo": {"desde": inicio, "hasta": fin},
        "total_ingresos": total_ingresos,
        "total_salidas": total_salidas,
        "balance": total_ingresos - total_salidas
    })

# ... (aquí iría todo el código que revisamos antes) ...

# -------------------- EJECUCIÓN --------------------
# Esto le dice a Flask: "Si ejecutas este archivo directamente, inicia el servidor"
if __name__ == '__main__':
    # debug=True permite que el servidor se recargue solo si cambias el código
    # port=5000 es el puerto estándar donde Flask escucha las peticiones
    app.run(debug=True, port=5000)