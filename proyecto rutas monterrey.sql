SELECT
   r.nombre_ruta,
   p.nombre_parada,
   ST_Distance(
      p.ubicacion,
	  ST_SetSRID(ST_MakePoint(-100.3130, 25.7250), 4326)::geography
   ) AS distancia_metros
FROM paradas p
JOIN rutas r ON p.ruta_id = r.id
WHERE ST_DWithin(
    p.ubicacion,
	ST_SetSRID(ST_MakePoint(-100.3130, 25.7250), 4326)::geography,
	2000 -- Buscando en un radio de 2 kilometros a la redonda
)
ORDER BY distancia_metros ASC;
