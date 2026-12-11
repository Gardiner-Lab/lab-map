# Lab Map

A Trellis Tools module: each lab's floor plans, with its fridges, freezers, cabinets and equipment marked.

- **Anyone in the lab** uploads the floor plan, as a PDF from the architect or facilities or as a picture. The labels a PDF
  uses for equipment (KK, VR, -20, -80, Kast, FC, BSC, INC…) are read with their positions, and the outline drawn round each
  is found in the drawing. Those are offered as suggested places to accept, rename or drop. Anything else is
  drawn as a box or an outline.
- **Everyone in the lab** pans and zooms the plan, finds a place by name or room, and clicks it. A fridge, freezer
  or cabinet shows the stock records kept there (from Lab Stocks). A piece of equipment shows today's bookings and
  opens its calendar (from Booking).
- **Inside a freezer or a unit**: somewhere that holds things can have a map of its own — a photograph of the
  freezer with its door open, or a drawing — marked up with its towers, racks or shelves, each of which lists the
  stocks kept in it. Clicking the freezer on the floor plan opens it, and a line above the map leads back out. It
  nests as deep as a lab needs. These maps are reached through their place, not from the list of maps.
  Where there is nothing to photograph — the inside of a tower is ten boxes — it is divided up instead: say
  how many and the drawing is made here, each box or shelf named and ready to hold stocks.
- `#place=<id>` opens the map on one place, so other tools (Lab Stocks' place column) can link to it.

Maps belong to one lab. Everyone in the lab sees them and draws on them: the people who know where things are
kept are the ones at the bench. Taking something away is narrower — a map or a place goes only at the hand of
whoever added it or one of the lab's lab admins. The suite's administrators have no extra rights here: they
manage accounts and access in the suite's portal, and on the map have what their role gives them in their own labs.
Stocks and bookings are fetched by the browser from those tools' own APIs, so their rules on who sees what hold.

## Running it

It runs inside the suite at `/map/`, behind the suite's proxy, which says who is signed in (`X-Suite-User`).
Part of the suite from Trellis Tools 2.61.0, which pins this image (`ghcr.io/gardiner-lab/lab-map`). To try a change
against a running suite, build it from here with the suite's `docker-compose.local.yml`, or beside it:

```sh
docker compose -f dev/compose.dev.yml up -d --build
```

Data: the `map-data` volume holds one database, `map.db`: the maps, their places, and each drawing (a PNG and a
small overview), so the suite's nightly database backup carries all of it.

## Tests

```sh
docker build -t lab-map:local . && docker run --rm lab-map:local python -m pytest -q
```

## Licence

AGPL-3.0 (it uses PyMuPDF, which is AGPL).
