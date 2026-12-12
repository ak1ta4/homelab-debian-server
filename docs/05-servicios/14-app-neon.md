# 14 — App visual de catálogo y descargas (Neon)

Contrato de APIs para que la interfaz visual (construida con Neon en el PC)
cubra el ciclo completo: **catálogo visual → elegir → descargar → ver**.
El servidor no expone nada nuevo: usa Radarr, Jellyfin y qBittorrent tal cual.

## URLs y acceso

| Servicio | URL | Autenticación |
|---|---|---|
| Radarr | `http://<IP_SERVIDOR>:7878` | cabecera `X-Api-Key` (clave en `/srv/multimedia/.env`, `RADARR_API`) |
| Jellyfin | `http://<IP_SERVIDOR>:8096` o `https://jellyfin.akit4.com` | cabecera `X-Emby-Token` o `?api_key=` (crear en Dashboard → Avanzado → Claves de API) |
| qBittorrent | `http://<IP_SERVIDOR>:8080` | `X-Session-Cookie` tras `POST /api/v2/auth/login` (usuario/contraseña en `.env`, `QB_USER`/`QB_PASS`) |

Los puertos publicados solo aceptan LAN y tailnet (reglas `DOCKER-USER`):
la app debe correr en el PC de casa o dentro de la tailnet, no en internet.

## Flujo 1 — catálogo visual (buscar)

```
GET /api/v3/movie/lookup?term=<texto>
Header: X-Api-Key: <RADARR_API>
```

Devuelve candidatos con `title`, `year`, `tmdbId`, `ratings`, `images`
(posters/portadas ya con URLs) y `alternateTitles`. Es la fuente visual:
poster, título, año. Para series: `/api/v3/series/lookup`.

## Flujo 2 — elegir y descargar (añadir con búsqueda)

```
POST /api/v3/movie
Header: X-Api-Key, Content-Type: application/json
{
  "title": "Spider-Man: Brand New Day",
  "tmdbId": 1103656,
  "qualityProfileId": 7,
  "rootFolderPath": "/data/Películas",
  "minimumAvailability": "released",
  "addOptions": { "searchForMovie": true, "monitor": "movieOnly" }
}
```

`searchForMovie: true` lanza la búsqueda en Prowlarr al instante (Radarr →
qBittorrent → cuarentena → Jellyfin, la cadena de siempre). Respuesta 201
con el `id` de la película. Series: `POST /api/v3/series` + `addOptions.searchForSeason`.

## Flujo 3 — estado de la descarga

```
GET /api/v3/queue?pageSize=50
```

Por registro: `title`, `trackedDownloadState` (`downloading`, `stalled`…),
`size`, `sizeleft`, `timeleft` (segundos estimados por Radarr),
`downloadClient`, `indexer`. Para seeds/velocidad finas, ir a qBittorrent:

```
POST /api/v2/auth/login  (form: username, password)  -> cookie SID
GET  /api/v2/torrents/info
```

Campos útiles: `num_seeds`, `num_complete`, `dlspeed` (bytes/s), `eta` (s),
`progress` (0–1), `state`.

## Flujo 4 — biblioteca (qué hay ya para ver)

```
GET /Items?Recursive=true&IncludeItemTypes=Movie&SortBy=DateCreated&SortOrder=Descending&Fields=PrimaryImageAspectRatio,MediaStreams
Header: X-Emby-Token: <clave Jellyfin>
```

Cada item trae `Name`, `ProductionYear`, `Id`, `ImageTags` (portada:
`/Items/{Id}/Images/Primary`). Series: `IncludeItemTypes=Series` +
`/Shows/{Id}/Seasons` para temporadas.

## Flujo 5 — ver

- **PC / navegador:** abrir el reproductor web de Jellyfin
  (`https://jellyfin.akit4.com/web/#/details?id={Id}`) o llamar
  `GET /Videos/{Id}/stream?static=true&mediaSourceId={Id}`.
- **Televisor LG:** la app oficial de Jellyfin del LG Content Store
  (appId 1030579); la app de Neon es el «mando de catálogo», no el reproductor
  de la tele.

## Notas

- **CORS:** Radarr y Jellyfin aceptan peticiones cross-origin de API; si algún
  navegador lo negara, se puede frontear con un proxy mínimo, pero en LAN no
  hace falta.
- **Sin secretos en el repo:** las claves van en `.env` del servidor o en las
  variables locales de la app; este documento solo describe el contrato.
- El perfil de calidad por defecto para añadir es el **7 (4K prioritaria (mixta))**:
  2160p primero, 1080p de respaldo, cutoff WEBDL-2160p y upgrades activados
  (creado el 2026-12-10; el 4 HD-1080p se queda como alternativa sin 4K);
  `rootFolderPath` debe ser `/data/Películas` (peliculas) o `/data/Series`.