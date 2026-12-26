BEGIN;

INSERT INTO rutas (id, nombre_ruta, descripcion)
VALUES
  (3, 'Ruta 214', 'Centro Monterrey - Guadalupe / Juarez'),
  (4, 'Ruta 311', 'San Nicolas - Apodaca / Parque Industrial')
ON CONFLICT (id) DO UPDATE
SET nombre_ruta = EXCLUDED.nombre_ruta,
    descripcion = EXCLUDED.descripcion;

INSERT INTO paradas (id, ruta_id, nombre_parada, latitud, longitud)
VALUES
  (5, 3, 'Alameda Mariano Escobedo', 25.6768, -100.3195),
  (6, 3, 'Exposicion / Linea 1', 25.6796, -100.2618),
  (7, 4, 'Av. Universidad / Sendero', 25.7689, -100.2932),
  (8, 4, 'Parque Industrial Apodaca', 25.7812, -100.1884)
ON CONFLICT (id) DO UPDATE
SET ruta_id = EXCLUDED.ruta_id,
    nombre_parada = EXCLUDED.nombre_parada,
    latitud = EXCLUDED.latitud,
    longitud = EXCLUDED.longitud;

SELECT setval(pg_get_serial_sequence('rutas', 'id'), COALESCE((SELECT MAX(id) FROM rutas), 1));
SELECT setval(pg_get_serial_sequence('paradas', 'id'), COALESCE((SELECT MAX(id) FROM paradas), 1));

COMMIT;