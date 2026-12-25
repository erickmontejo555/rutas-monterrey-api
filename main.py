from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import psycopg2

app = FastAPI(title="API de Transporte Monterrey")

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Permite cualquier origen (ideal para desarrollo local)
    allow_credentials=True,
    allow_methods=["*"], # Permite GET, POST, etc.
    allow_headers=["*"], # Permite todos los headers
)

# configuracion de tu conexion a PostgreSQL
# Reemplaza 'tu_contraseña' por la contraseña con la que entras a pgAdmin
DB_CONFIG = {
    "dbname": "postgres",
    "user": "postgres",
    "password": "Hazard1031@",
    "host": "localhost",
    "port": "5432"
}

# Estructura de la base de datos para crear una nueva parada
class ParadaCreate(BaseModel):
    nombre_parada: str
    ruta_id: int
    lat: float
    lon: float

@app.get("/")
def inicio():
    return {"mensaje": "Bienvenido a la API de Transporte Monterrey!"}

# Ruta para buscar paradas cercanas enviando latitud y longitud por la URL
@app.get("/paradas-cercanas/")
def buscar_paradas(lat: float, lon: float, radio: float = 2000):
    try:
        # conectarnos a la base de datos
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        # Consulta espacial con PostGIS
        query = """
            SELECT
                 p.id,
                 p.nombre_parada,
                 p.latitud,
                 p.longitud,
                 p.ruta_id,
                 ST_Distance(p.ubicacion::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography) AS distancia_metros
            FROM paradas p
            JOIN rutas r ON p.ruta_id = r.id
            WHERE ST_DWithin(
                 p.ubicacion::geography,
                 ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                 %s
            )
            ORDER BY distancia_metros;
        """

        # Ojo con el orden: Longitud (X) va primero en ST_MakePoint, luego Latitud (Y)
        # Se pasa (lon, lat) para el calculo de distancia y luego para el filtro DWithin, y por ultimo el radio .
        cursor.execute(query, (lon, lat, lon, lat, radio))
        filas = cursor.fetchall()

        paradas_encontradas = []
        for row in filas:
            paradas_encontradas.append({
                "id": row[0],
                "nombre_parada": row[1],
                "latitud": row[2],
                "longitud": row[3],
                "ruta_id": row[4],
                "distancia_metros": round(row[5], 2) # Redondeamos a 2 decimales
            })

        cursor.close()
        conexion.close()

        return {
            "punto_referencia": {"lat": lat, "lon": lon},
            "radio_busqueda_metros": radio,
            "total_encontradas": len(paradas_encontradas),
            "paradas": paradas_encontradas
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Nueva Ruta: Para registrar una nueva parada en la base de datos
@app.post("/parada/")
def crear_parada(parada: ParadaCreate):
    try: 
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        # 1. Validacion: Comprobamos si la ruta existe antes de crear la parada
        cursor.execute("SELECT id FROM rutas WHERE id = %s;", (parada.ruta_id,))
        ruta_existente = cursor.fetchone()

        if not ruta_existente:
            cursor.close()
            conexion.close()
            raise HTTPException(
                status_code=400,
                detail=f"La ruta ID {parada.ruta_id} no existe. No se puede crear la parada."
            )

        # 2. Insertar incluyendo latitud, longitud y el punto PostGIS
        query = """
             INSERT INTO paradas (nombre_parada, latitud, longitud, ubicacion, ruta_id)
             VALUES (%s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326), %s)
             RETURNING id;
        """

        cursor.execute(query, (
            parada.nombre_parada,
            parada.lat,     # Columna latitud
            parada.lon,     # Columna longitud
            parada.lon,     # X (Longitud para ST_MakePoint)
            parada.lat,     # Y (Latitud para ST_MakePoint)
            parada.ruta_id  # ID de la ruta         
        ))

        nuevo_id = cursor.fetchone()[0]
        conexion.commit()

        cursor.close()
        conexion.close()

        return {
            "mensaje": "parada creada exitosamente",
            "id_parada": nuevo_id,
            "nombre_parada": parada.nombre_parada,
            "ruta_id": parada.ruta_id                    
        }

    except Exception as he:
        raise he
    except Exception as e:
            # Esto imprimira el error exacto en la respuesta Swagger
            raise HTTPException(status_code=500, detail=str(e))
    
@app.delete("/paradas/{parada_id}")
def eliminar_parada(parada_id: int):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        query = "DELETE FROM paradas WHERE id = %s RETURNING ID;"
        cursor.execute(query, (parada_id,))
        eliminado = cursor.fetchone()

        if not eliminado:
            raise HTTPException(status_code=404, detail="Parada no encontrada")

        conexion.commit()
        cursor.close()
        conexion.close()

        return {"mensaje": "Parada eliminada exitosamente", "id_parada": parada_id}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/paradas/{parada_id}")
def actualizar_parada(parada_id: int, parada: ParadaCreate):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        # Actualizamos todos los campos y recalculamos la ubicacion espacial con PostGIS
        query = """
            UPDATE paradas
            SET nombre_parada = %s,
                ruta_id = %s,
                latitud = %s,
                longitud = %s,
                ubicacion = ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
            WHERE id = %s
            RETURNING id;
        """

        cursor.execute(query, (
            parada.nombre_parada,
            parada.ruta_id,
            float(parada.lat),
            float(parada.lon),
            float(parada.lon),
            float(parada.lat),
            parada_id
        ))

        actualizado = cursor.fetchone()

        if not actualizado:
           raise HTTPException(status_code=404, detail="Parada no encontrada")

        conexion.commit()
        cursor.close()
        conexion.close()

        return {
            "mensaje": "Parada actalizada exitosamente",
            "id_parada": parada_id,
            "nombre_parada": parada.nombre_parada,
            "ruta_id": parada.ruta_id,
            "latitud": parada.lat,
            "longitud": parada.lon
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/paradas/")
def listar_paradas():
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        # Consultamos todas las paradas registradas
        query = "SELECT id, nombre_parada, ruta_id, latitud, longitud FROM paradas;"
        cursor.execute(query)
        filas = cursor.fetchall()

        cursor.close()
        conexion.close()

        # Transformamos los resultados a una lista de diccionarios organizada
        paradas = []
        for fila in filas:
            paradas.append({
                "id": fila[0],
                "nombre_parada": fila[1],
                "ruta_id": fila[2],
                "latitud": fila[3],
                "longitud": fila[4]
            })

        return {
            "total_paradas": len(paradas),
            "paradas": paradas
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
from pydantic import BaseModel

class RutasCreate(BaseModel):
    nombre_ruta: str
    descripcion: str

@app.post("/rutas/")
def crear_ruta(ruta: RutasCreate):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        query = """
            INSERT INTO rutas (nombre_ruta, descripcion)
            VALUES (%s, %s)
            RETURNING id;
        """

        cursor.execute(query, (ruta.nombre_ruta, ruta.descripcion))
        nuevo_id = cursor.fetchone()[0]

        conexion.commit()
        cursor.close()
        conexion.close()

        return {
            "mensaje": "Ruta creada exitosamente",
            "id_ruta": nuevo_id,
            "nombre_ruta": ruta.nombre_ruta,
            "descripcion": ruta.descripcion
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

import os
DATABASE_URL = os.getenv("DATABASE_URL")

def obtener_conexion():
    if DATABASE_URL:
        url = DATABASE_URL.replace("postgres://", "postgrest://", 1)
        return psycopg2.connect(url, sslmode="require")
    return psycopg2.connect(**DB_CONFIG)

@app.get("/rutas/")
def listar_rutas():
    try:
        conexion = obtener_conexion()
        cursor = conexion.cursor()

        # Consultamos todas las rutas registradas
        query = "SELECT id, nombre_ruta, descripcion FROM rutas;"
        cursor.execute(query)
        filas = cursor.fetchall()

        cursor.close()
        conexion.close()

        # Transformamos los resultados a una lista organizada de diccionarios
        rutas = []
        for fila in filas:
            rutas.append({
                "id": fila[0],
                "nombre_ruta": fila[1],
                "descripcion": fila [2]
            })

        return {
            "total_rutas": len(rutas),
            "rutas": rutas
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=(e))

@app.put("/rutas/{ruta_id}")
def actualizar_ruta(ruta_id: int, ruta: RutasCreate):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        query = """
            UPDATE rutas
            SET nombre_ruta = %s,
                descripcion = %s
            WHERE id = %s
            RETURNING id;
        """

        cursor.execute(query, (
            ruta.nombre_ruta,
            ruta.descripcion,
            ruta_id
        ))

        actualizado = cursor.fetchone()

        if not actualizado:
            raise HTTPException(status_code=404, detail="Ruta no encontrada")

        conexion.commit()
        cursor.close()
        conexion.close()

        return {
            "mensaje": "Ruta actualizada exitosamente",
            "id_ruta": ruta_id,
            "nombre_ruta": ruta.nombre_ruta,
            "descripcion": ruta.descripcion
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/rutas/{ruta_id}")
def eliminar_ruta(ruta_id: int):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        query = "DELETE FROM rutas WHERE id = %s RETURNING id;"
        cursor.execute(query, (ruta_id,))
        eliminado = cursor.fetchone()

        if not eliminado:
            raise HTTPException(status_code=404, detail="Ruta no encontrada")

        conexion.commit()
        cursor.close()
        conexion.close()

        return {
            "mensaje": "Ruta eliminada exitosamente",
            "id_ruta": ruta_id
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/rutas/{ruta_id}/parada")
def listar_paradas_por_ruta(ruta_id: int):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        # 1. Primero verificamos si la ruta existe
        cursor.execute("SELECT id, nombre_ruta, descripcion FROM rutas WHERE id = %s;", (ruta_id,))
        ruta = cursor.fetchone()

        if not ruta:
            cursor.close()
            conexion.close()
            raise HTTPException(status_code=404, detail=f"la ruta con ID {ruta_id} no fue encontrada")

        # 2. Consultamos las paradas asociadas a esta ruta
        # Nota: Asumimos que tu tabla paradas tiene una columna llamada 'ruta_id'
        query = """
            SELECT id, nombre_parada, latitud, longitud
            FROM paradas
            WHERE ruta_id = %s;
         """
        cursor.execute(query, (ruta_id,))
        filas = cursor.fetchall()

        lista_paradas = []
        for row in filas:
            lista_paradas.append({
                "id": row[0],
                "nombre_parada": row[1],
                "latitud": row[2],
                "longitud": row[3]
            })

        cursor.close()
        conexion.close()

        return {
            "ruta": {
                "id": ruta[0],
                "nombre_ruta": ruta[1],
                "descripcion": ruta[2]
            },
            "total_paradas": len(lista_paradas),
            "paradas": lista_paradas           
        }

    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

from typing import List

# Modelo para recibir cada punto del trayecto
class CoordenadaPunto(BaseModel):
    lat: float
    lon: float

class RutaTrazoCreate(BaseModel):
    puntos: List[CoordenadaPunto]

@app.put("/rutas/{ruta_id}/trazo")
def actualizar_trazo_ruta(ruta_id: int, datos: RutaTrazoCreate):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        # 1. Validar que la ruta exista
        cursor.execute("SELECT id FROM rutas WHERE id = %s;",(ruta_id,))
        if not cursor.fetchone():
            cursor.close()
            conexion.close()
            raise HTTPException(
                status_code=404,
                detail=f"La ruta con ID {ruta_id} no fue encontrada."
            )
        # 2. Construir la geometria LineString a partir de la lista de puntos (lon lat)
        # PostGIS requiere el formato WKT: 'LINESTRING(lon1 lat1, lon2 lat2, ...)'
        if len(datos.puntos) < 2:
            raise HTTPException(
                status_code=400,
                detail="Se requieren al menos 2 puntos para trazar una linea de ruta."
            )

        puntos_wkt = ", ".join([f"{p.lon} {p.lat}" for p in datos.puntos])
        wkt_string = f"LINESTRING({puntos_wkt})"

        # 3. Actualizar la base de datos con ST_GeomFromText
        query = """
            UPDATE rutas
            SET trazo = ST_GeomFromText(%s, 4326)
            WHERE id = %s;
        """

        cursor.execute(query, (wkt_string, ruta_id))
        conexion.commit()

        cursor.close()
        conexion.close()

        return {
            "mensaje": "Trazo de la ruta actualizado exitosamente",
            "ruta_id": ruta_id,
            "total_puntos_trazo": len(datos.puntos)
        }

    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/buscar-rutas/")
def buscar_rutas_cercanas_al_punto(lat: float, lon: float, radio_metros: float = 500.0):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        # Consulta espacial usando ST_DWithin sobre la columna trazo de las rutas
        query = """
            SELECT id, nombre_ruta, descripcion
            FROM rutas
            WHERE trazo IS NOT NULL
              AND ST_DWithin(
                  trazo::geography,
                  ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                  %s
              );
        """

        # Recuerda: Longitud (X) va primero, luego Latitud (Y), y al final el radio en metros
        cursor.execute(query, (lon, lat, radio_metros))
        filas = cursor.fetchall()

        rutas_encontradas = []
        for row in filas:
            rutas_encontradas.append({
                "ruta_id": row[0],
                "nombre_ruta": row[1],
                "descripcion": row[2]
            })

        cursor.close()
        conexion.close()

        return {
            "punto_consulta": {"lat": lat, "lon": lon},
            "radio_busqueda_metros": radio_metros,
            "total_rutas": len(rutas_encontradas),
            "rutas_disponibles": rutas_encontradas
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

import json

@app.get("/rutas/{ruta_id}/detalle-completo")
def obtener_detalle_completo_ruta(ruta_id: int):
    try:
        # Usar 'with' asegura que la conexion y el cursor se cierren solos y nunca se queden trabados
        with psycopg2.connect(**DB_CONFIG) as conexion:
            with conexion.cursor() as cursor:

                # 1. Obtener datos de la ruta y trazo
                cursor.execute("""
                    SELECT id, nombre_ruta, descripcion, ST_AsGeoJSON(trazo)::json AS trazo
                    FROM rutas
                    WHERE id = %s;
                """, (ruta_id,))
                ruta_row = cursor.fetchone()

                if not ruta_row:
                    raise HTTPException(status_code=404, detail="Ruta no encontrada")

                r_id, nombre_ruta, descripcion, trazo_geojson = ruta_row

                # 2. Obtener las paradas asociadas a esta ruta
                cursor.execute("""
                    SELECT id, nombre_parada, latitud, longitud
                    FROM paradas 
                    WHERE ruta_id = %s;
                """, (ruta_id,))

                paradas_rows = cursor.fetchall()
                lista_paradas = []
                for p_id, p_nombre, p_lat, p_lon in paradas_rows:
                    lista_paradas.append({
                        "id": p_id,
                        "nombre_parada": p_nombre,
                        "latitud": p_lat,
                        "longitud": p_lon
                    })

                return {
                    "ruta": {
                        "id": r_id,
                        "nombre_ruta": nombre_ruta,
                        "descripcion": descripcion,
                        "trazo": trazo_geojson
                    },
                    "total_paradas": len(lista_paradas),
                    "paradas": lista_paradas
                }

    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/planificar-viaje/")
def planificar_viaje(
    origen_lat: float,
    origen_lon: float,
    destino_lat: float,
    destino_lon: float,
    radio_metros: float = 2000.0
):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        # Consulta para encontrar rutas que pasen cerca del origen y tambien cerca del destino
        query = """
            SELECT id, nombre_ruta, descripcion
            FROM rutas
            WHERE trazo IS NOT NULL
              AND ST_DWithin(
                  trazo::geography,
                  ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                  %s
              )
              AND ST_DWithin(
                trazo::geography,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                %s
              );
        """
        # Agrupamos los 6 parametros en orden exacto:
        # 1-3: Origen (lon, lat, radio)
        # 4-6: destino(lon, lat, radio)
        # Pasamos primero el origen (lon, lat, radio) y luego  el destino (lon, lat, radio)
        cursor.execute(query, ( 
            origen_lon, origen_lat, radio_metros,
            destino_lon, destino_lat, radio_metros
        ))

        filas = cursor.fetchall()

        rutas_sugeridas = []
        for row in filas:
            rutas_sugeridas.append({
                "ruta_id": row[0],
                "nombre_ruta": row[1],
                "descripcion": row[2]
            })

        cursor.close()
        conexion.close()

        return {
            "origen": {"lat": origen_lat, "lon": origen_lon},
            "destino": {"lat": destino_lat, "lon": destino_lon},
            "radio_proximidad_metros": radio_metros,
            "total_rutas_compatibles": len(rutas_sugeridas),
            "rutas_sugeridas": rutas_sugeridas
        }

    except Exception as e:
        print("ERROR:", str(e))
        raise HTTPException(status_code=500, detail=str(e))

from pydantic import BaseModel, EmailStr

# Modelos Pydantic para validacion de datos
class UsuarioCreate(BaseModel):
    nombre: str
    correo: EmailStr
    password: str

class FavoritoCreate(BaseModel):
    usuario_id: int
    ruta_id: int

@app.post("/usuarios/")
def registrar_usuario(usuario: UsuarioCreate):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        # Validar si el correo ya existe
        cursor.execute("SELECT id FROM usuarios WHERE correo = %s;",(usuario.correo,))
        if cursor.fetchone():
            cursor.close()
            conexion.close()
            raise HTTPException(status_code=400, detail="El correo ya esta registrado.")

        query = """
            INSERT INTO usuarios (nombre, correo, password)
            VALUES (%s, %s, %s) RETURNING id, nombre, correo;
        """
        cursor.execute(query, (usuario.nombre, usuario.correo, usuario.password))
        nuevo_usuario = cursor.fetchone()
        conexion.commit()

        cursor.close()
        conexion.close()

        return {
            "mensaje": "Usario registrado exitosamente",
            "usuario": {
                "id": nuevo_usuario[0],
                "nombre": nuevo_usuario[1],
                "correo": nuevo_usuario[2]
            }
        }
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/favoritos/")
def agregar_ruta_favorita(fav: FavoritoCreate):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        # Insertar ruta a favoritos del usuario
        query = """
            INSERT INTO favoritos (usuario_id, ruta_id)
            VALUES (%s, %s) RETURNING id;
        """
        cursor.execute(query, (fav.usuario_id, fav.ruta_id))
        fav_id = cursor.fetchone()[0]
        conexion.commit()

        cursor.close()
        conexion.close()

        return {"mensaje": "Ruta agregada a favoritos exitosamente", "favorito_id": fav_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/usuarios/{usuario_id}/favoritos")
def obtener_favoritos_usuario(usuario_id: int):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        query = """
            SELECT r.id, r.nombre_ruta, r.descripcion
            FROM favoritos f
            JOIN rutas r ON f.ruta_id = r.id
            WHERE f.usuario_id = %s;
        """
        cursor.execute(query, (usuario_id,))
        filas = cursor.fetchall()

        rutas_favoritas = []
        for row in filas:
            rutas_favoritas.append({
                "ruta_id": row[0],
                "nombre_ruta": row[1],
                "descripcion": row[2]
            })

        cursor.close()
        conexion.close()

        return {
            "usuario_id": usuario_id,
            "total_favoritos": len(rutas_favoritas),
            "rutas_favoritas": rutas_favoritas
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/rutas/")
def listar_rutas():
    try:
        with psycopg2.connect(**DB_CONFIG) as conexion:
            with conexion.cursor() as cursor:
                cursor.execute("SELECT id, nombre_ruta, descripcion FROM rutas;")
                rows = cursor.fetchall()

                rutas_lista = []
                for r_id, r_nombre, r_desc in rows:
                    rutas_lista.append({
                        "id": r_id,
                        "nombre_ruta": r_nombre,
                        "descripcion": r_desc
                    })
                return {"rutas": rutas_lista}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/rutas-cercanas/")
def rutas_cercanas(lat: float, lon: float, radio: float = 2000):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        query = """
            SELECT DISTINCT ON (r.id)
                r.id AS ruta_id,
                r.nombre_ruta,
                r.descripcion,
                p.id AS parada_id,
                p.nombre_parada,
                p.latitud,
                p.longitud,
                ROUND(
                    ST_Distance(
                        p.ubicacion::geography,
                        ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                    )::numeric,
                    2
                ) AS distancia_metros
            FROM paradas p
            JOIN rutas r ON p.ruta_id = r.id
            WHERE ST_DWithin(
                p.ubicacion::geography,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                %s
            )
            ORDER BY r.id, distancia_metros ASC;
        """
        cursor.execute(query, (lon, lat, lon, lat, radio))
        filas = cursor.fetchall()

        # Ordenar la lista final de menor a mayor distancia de la parada mas proxima
        filas_ordenadas = sorted(filas, key=lambda row: float(row[7]))

        rutas_disponibles = []
        for row in filas_ordenadas:
            rutas_disponibles.append({
                "ruta_id": row[0],
                "nombre_ruta": row[1],
                "descripcion": row[2],
                "parada_mas_cercana": {
                    "id": row[3],
                    "nombre_parada": row[4],
                    "latitud": row[5],
                    "longitud": row[6],
                    "distancia_metros": float(row[7])
                }
            })

        cursor.close()
        conexion.close()

        return {
            "punto_referencia": {"lat": lat, "lon": lon},
            "radio_busqueda_metros": radio,
            "total_rutas": len(rutas_disponibles),
            "rutas": rutas_disponibles
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/buscar-viaje/")
def buscar_viaje(
    lat_origen: float,
    lon_origen: float,
    lat_destino: float,
    lon_destino: float,
    radio_metros: float = 2000,
):
    try:
        conexion = psycopg2.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        query = """
            WITH paradas_origen AS(
                SELECT DISTINCT ON  (p.ruta_id)
                    p.ruta_id,
                    p.id AS parada_subida_id,
                    p.nombre_parada AS parada_subida_nombre,
                    p.latitud AS parada_subida_lat,
                    p.longitud AS parada_subida_lon,
                    ROUND(
                        ST_Distance(
                            p.ubicacion::geography,
                            ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                        )::numeric,
                        2
                    ) AS dist_origen_m
                FROM paradas p
                WHERE ST_DWithin(
                    p.ubicacion::geography,
                    ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                    %s
                )
                ORDER BY p.ruta_id, dist_origen_m ASC
            ),
            paradas_destino AS (
                SELECT DISTINCT ON (p.ruta_id)
                    p.ruta_id,
                    p.id AS parada_bajada_id,
                    p.nombre_parada AS parada_bajada_nombre,
                    p.latitud AS parada_bajada_lat,
                    p.longitud AS parada_bajada_lon,
                    ROUND(
                        ST_Distance(
                            p.ubicacion::geography,
                            ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography
                        )::numeric,
                        2
                    ) AS dist_destino_m
                FROM paradas p
                WHERE ST_DWithin(
                    p.ubicacion::geography,
                    ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                    %s
                )
                ORDER BY p.ruta_id, dist_destino_m ASC
            )
            SELECT
                r.id AS ruta_id,
                r.nombre_ruta,
                r.descripcion,
                po.parada_subida_id,
                po.parada_subida_nombre,
                po.parada_subida_lat,
                po.parada_subida_lon,
                po.dist_origen_m,
                pd.parada_bajada_id,
                pd.parada_bajada_nombre,
                pd.parada_bajada_lat,
                pd.parada_bajada_lon,
                pd.dist_destino_m,
                (po.dist_origen_m + pd.dist_destino_m) AS distancia_caminata_total_m
            FROM paradas_origen po
            JOIN paradas_destino pd ON po.ruta_id = pd.ruta_id
            JOIN rutas r ON r.id = po.ruta_id
            ORDER BY distancia_caminata_total_m ASC;
        """


        params = (
            lon_origen, lat_origen, lon_origen, lat_origen, radio_metros,
            lon_destino, lat_destino, lon_destino, lat_destino, radio_metros,
        )
        cursor.execute(query, params)
        filas = cursor.fetchall()

        opciones = []
        for row in filas:
            opciones.append({
                "ruta_id": row[0],
                "nombre_ruta": row[1],
                "descripcion": row[2],
                "subida": {
                    "parada_id": row[3],
                    "nombre_parada": row[4],
                    "latitud": row[5],
                    "longitud": row[6],
                    "distancia_metros": float(row[7]),
                },
                "bajada": {
                    "parada_id": row[8],
                    "nombre_parada": row[9],
                    "latitud": row[10],
                    "longitud": row[11],
                    "distancia_metros": float(row[12]),
                },
                "distancia_caminata_total_m": float(row[13]),
            })
        cursor.close()
        conexion.close()

        return {
            "origen": {"lat": lat_origen, "lon": lon_origen},
            "destino": {"lat": lat_destino, "lon": lon_destino},
            "radio_metros": radio_metros,
            "total_opciones": len(opciones),
            "opciones_viaje": opciones,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))