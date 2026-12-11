"""
Each lab's maps and the places on them.

A map belongs to one lab: its members see it, upload the drawing and mark the
places; its lab admins may also clear up what others added. The suite's
administrators have no more say over a lab's maps than anyone else.

A place is a fridge, freezer, cabinet or piece of equipment: an outline on the
drawing, a name, and what it links to: Booking's equipment by id, and Stocks,
whose records name the place.
"""

import json
import os
from typing import List, Optional

from app import db, people, plans
from app.people import Person

KINDS = {
    'fridge': 'Fridge (4 °C)',
    'freezer20': 'Freezer (-20 °C)',
    'freezer80': 'Freezer (-80 °C)',
    'fridgefreezer': 'Fridge-freezer',
    'coldroom': 'Cold room',
    'cabinet': 'Cabinet',
    'shelf': 'Shelf or rack',
    'equipment': 'Equipment',
    'room': 'Room',
    # What is inside a freezer or a shelving unit, on a map of its own (see "inside maps").
    'rack': 'Rack or tower',
    'drawer': 'Drawer',
    'box': 'Box',
    'other': 'Other',
}
# Where stocks are kept, as opposed to what is booked: these show the stocks in them.
STORAGE = {'fridge', 'freezer20', 'freezer80', 'fridgefreezer', 'coldroom', 'cabinet', 'shelf', 'room',
           'rack', 'drawer', 'box', 'other'}
# What a place of this kind holds, offered as the name of its inside map.
INSIDE_NAMES = {'freezer20': 'Inside', 'freezer80': 'Inside', 'fridge': 'Inside', 'fridgefreezer': 'Inside',
                'coldroom': 'Inside', 'cabinet': 'Shelves', 'shelf': 'Shelves', 'rack': 'Inside'}
MAX_UPLOAD = 60 * 1024 * 1024


class Forbidden(Exception):
    pass


class NotFound(Exception):
    pass


class Removed(NotFound):
    """It was there, and has been taken off its map: said so, to someone who could see that map."""


def _text(value, limit: int) -> str:
    return str(value or '').strip()[:limit]


def _lab_names() -> dict:
    return {lab['id']: lab['name'] for lab in people.labs()}


def can_see(person: Person, lab_id: str) -> bool:
    return lab_id in person.lab_ids


def can_edit(person: Person, lab_id: str) -> bool:
    """
    Anyone in the lab draws its maps: the people who know where things are kept are the ones at the
    bench, not only the lab admins, and a map nobody may correct goes stale.
    """
    return lab_id in person.lab_ids


def can_remove(person: Person, lab_id: str, created_by: Optional[str]) -> bool:
    """
    Taking something away is not the same as correcting it: whoever made it may undo their own work,
    and a lab admin of the lab may clear up anyone's.
    """
    return (lab_id in person.admin_lab_ids
            or bool(created_by) and created_by == person.username)


def _map_row(conn, map_id: str):
    row = conn.execute('SELECT * FROM maps WHERE id = ? AND deleted_at IS NULL', (map_id,)).fetchone()
    if row is None:
        raise NotFound('No such map')
    return row


def _seen(person: Person, conn, map_id: str):
    row = _map_row(conn, map_id)
    if not can_see(person, row['lab_id']):
        raise NotFound('No such map')
    return row


def _editable(person: Person, conn, map_id: str):
    row = _seen(person, conn, map_id)
    if not can_edit(person, row['lab_id']):
        raise Forbidden("Only the lab's own people change its maps")
    return row


def _removable(person: Person, conn, map_id: str, created_by: Optional[str], what: str):
    """Whoever made it, or a lab admin of the map's lab."""
    row = _seen(person, conn, map_id)
    if not can_remove(person, row['lab_id'], created_by):
        raise Forbidden(f"{what} can be taken away by whoever added it, or by the lab's lab admins")
    return row


def map_dict(person: Person, row, places: Optional[List[dict]] = None, labs: Optional[dict] = None) -> dict:
    labs = labs if labs is not None else _lab_names()
    editable = can_edit(person, row['lab_id'])
    out = {
        'id': row['id'], 'lab_id': row['lab_id'], 'lab': labs.get(row['lab_id'], ''),
        'name': row['name'], 'description': row['description'],
        'width': row['width'], 'height': row['height'], 'source_name': row['source_name'],
        'updated_at': row['updated_at'], 'can_edit': editable,
        'can_remove': can_remove(person, row['lab_id'], row['created_by']),
        'created_by': row['created_by'],
        'drawing': f"/plans/{row['id']}.png?v={row['updated_at']}",
        'overview': f"/plans/{row['id']}-overview.png?v={row['updated_at']}",
    }
    out['inside_of'] = row['inside_of'] if 'inside_of' in row.keys() else None
    if places is not None:
        out['places'] = places
        # Suggestions are for whoever marks the places.
        out['suggestions'] = json.loads(row['suggestions'] or '[]') if editable else []
    return out


def place_dict(row, map_row=None, labs: Optional[dict] = None, inside: Optional[str] = None,
               person: Optional[Person] = None, lab_id: str = '') -> dict:
    out = {
        'id': row['id'], 'map_id': row['map_id'], 'kind': row['kind'], 'name': row['name'],
        'room': row['room'], 'shape': json.loads(row['shape']), 'resource_id': row['resource_id'],
        'match': row['match'], 'notes': row['notes'], 'storage': row['kind'] in STORAGE,
        # The map of what is inside this one, if it has been drawn: a freezer's towers, a unit's shelves.
        'inside_map_id': inside,
        'can_have_inside': row['kind'] in STORAGE,
        'created_by': row['created_by'],
    }
    if person is not None:
        out['can_remove'] = can_remove(person, lab_id or (map_row['lab_id'] if map_row is not None else ''),
                                       row['created_by'])
    if map_row is not None:
        out['map'] = map_row['name']
        out['lab_id'] = map_row['lab_id']
        if labs is not None:
            out['lab'] = labs.get(map_row['lab_id'], '')
    return out


# --- maps ------------------------------------------------------------------------

def _inside_maps(conn, place_ids) -> dict:
    """{place id: the id of the map of its inside}, for the places that have one."""
    ids = list(place_ids)
    if not ids:
        return {}
    marks = ', '.join('?' * len(ids))
    return {r['inside_of']: r['id'] for r in conn.execute(
        f'SELECT id, inside_of FROM maps WHERE deleted_at IS NULL AND inside_of IN ({marks})', ids)}


def visible(person: Person) -> List[dict]:
    """The floor plans. A map of the inside of a freezer is reached through that freezer, not listed here."""
    labs = _lab_names()
    with db.connect() as conn:
        rows = conn.execute('SELECT m.*, (SELECT COUNT(*) FROM places p WHERE p.map_id = m.id) AS n '
                            'FROM maps m WHERE m.deleted_at IS NULL AND m.inside_of IS NULL '
                            'ORDER BY m.name COLLATE NOCASE').fetchall()
    out = []
    for r in rows:
        if can_see(person, r['lab_id']):
            d = map_dict(person, r, labs=labs)
            d['places_count'] = r['n']
            out.append(d)
    # Their own labs' maps first.
    mine = person.lab_ids
    return sorted(out, key=lambda m: (m['lab_id'] not in mine, m['lab'].lower(), m['name'].lower()))


def get(person: Person, map_id: str) -> dict:
    with db.connect() as conn:
        row = _seen(person, conn, map_id)
        places = conn.execute('SELECT * FROM places WHERE map_id = ? ORDER BY name COLLATE NOCASE', (map_id,)).fetchall()
        inside = _inside_maps(conn, [p['id'] for p in places])
        out = map_dict(person, row, [place_dict(p, inside=inside.get(p['id']), person=person,
                                                 lab_id=row['lab_id']) for p in places])
        # A map of an inside says the whole way back out: the freezer it is in, the floor that is on.
        # Outermost first, so the page can write "Second floor › -80 freezer 1 › Towers › Tower 3".
        trail = []
        at = row['inside_of']
        while at and len(trail) < 12:
            up = conn.execute('SELECT p.id, p.name, p.map_id, m.name AS map_name, m.inside_of FROM places p '
                              'JOIN maps m ON m.id = p.map_id WHERE p.id = ?', (at,)).fetchone()
            if up is None:
                break
            trail.append({'id': up['id'], 'name': up['name'], 'map_id': up['map_id'], 'map_name': up['map_name']})
            at = up['inside_of']
        trail.reverse()
        out['trail'] = trail
        out['inside_of_place'] = trail[-1] if trail else None
    return out


def _save(conn, img, map_id: str) -> None:
    """The drawing, and its overview, kept in the database: the suite's backup copies them with it."""
    for size, data in (('full', plans.png(img)), ('overview', plans.overview(img))):
        conn.execute('INSERT OR REPLACE INTO drawings (map_id, size, png) VALUES (?, ?, ?)', (map_id, size, data))


def drawing(person: Person, map_id: str, overview: bool = False):
    """The drawing as PNG bytes, and when it last changed (for the browser's cache)."""
    with db.connect() as conn:
        row = _seen(person, conn, map_id)
        found = conn.execute('SELECT png FROM drawings WHERE map_id = ? AND size = ?',
                             (map_id, 'overview' if overview else 'full')).fetchone()
        if found is None and overview:
            found = conn.execute("SELECT png FROM drawings WHERE map_id = ? AND size = 'full'", (map_id,)).fetchone()
    if found is None:
        raise NotFound('This map has no drawing')
    return found['png'], row['updated_at']


def _read_upload(data: bytes, filename: str, page: int):
    if not data:
        raise ValueError('Choose a PDF or picture of the floor plan')
    if len(data) > MAX_UPLOAD:
        raise ValueError(f'The file is over {MAX_UPLOAD // (1024 * 1024)} MB')
    return plans.read(data, filename, page)


def create(person: Person, lab_id: str, name: str, data: bytes, filename: str, page: int = 0) -> dict:
    lab_id = _text(lab_id, 40)
    if not can_edit(person, lab_id):
        raise Forbidden("Only the lab's own people add its maps")
    name = _text(name, 120) or os.path.splitext(os.path.basename(filename or ''))[0][:120] or 'Floor plan'
    img, suggestions = _read_upload(data, filename, page)
    map_id = plans.new_id()
    with db.connect() as conn:
        _save(conn, img, map_id)
        conn.execute('INSERT INTO maps (id, lab_id, name, width, height, source_name, suggestions, created_by) '
                     'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                     (map_id, lab_id, name, img.width, img.height, _text(os.path.basename(filename or ''), 200),
                      json.dumps(suggestions), person.username))
    return get(person, map_id)


def create_inside(person: Person, place_id: str, name: str, data: bytes, filename: str, page: int = 0) -> dict:
    """
    A map of what is inside a place: a picture or PDF of a freezer with its towers and racks, or of a
    shelving unit with its shelves, which is then marked up the way a floor plan is. It belongs to the
    same lab as the place, and is reached by clicking that place rather than from the list of maps.
    """
    with db.connect() as conn:
        place = _place_row(conn, place_id)
        parent = _editable(person, conn, place['map_id'])
        if place['kind'] not in STORAGE:
            raise ValueError('Only somewhere that holds things can have a map of its inside')
        if _inside_maps(conn, [place_id]).get(place_id):
            raise ValueError(f'“{place["name"]}” already has a map of its inside')
    name = _text(name, 120) or INSIDE_NAMES.get(place['kind'], 'Inside')
    img, suggestions = _read_upload(data, filename, page)
    map_id = plans.new_id()
    with db.connect() as conn:
        _save(conn, img, map_id)
        conn.execute('INSERT INTO maps (id, lab_id, name, width, height, source_name, suggestions, '
                     'inside_of, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                     (map_id, parent['lab_id'], name, img.width, img.height,
                      _text(os.path.basename(filename or ''), 200), json.dumps(suggestions), place_id,
                      person.username))
    return get(person, map_id)


MAX_CELLS = 200


def grid_labels(rows: int, cols: int, style: str, prefix: str) -> List[str]:
    """What each cell is called: "Box 1, 2, 3…" down a tower, or "A1, A2…" across a box's grid."""
    if style == 'grid':
        return [f'{chr(ord("A") + r)}{c + 1}' for r in range(rows) for c in range(cols)]
    return [f'{prefix} {n + 1}'.strip() for n in range(rows * cols)]


def create_inside_grid(person: Person, place_id: str, data: dict) -> dict:
    """
    The inside of something divided up, without a picture of it: a tower is ten boxes stacked, a unit
    is five shelves. The drawing is made here and each cell marked as a place, so a lab does not need
    to photograph every tower to say what is in it.
    """
    rows = int(data.get('rows') or 0)
    cols = int(data.get('cols') or 1)
    if not 1 <= rows <= 50 or not 1 <= cols <= 26:
        raise ValueError('Rows must be 1 to 50 and columns 1 to 26')
    if rows * cols > MAX_CELLS:
        raise ValueError(f'That is more than {MAX_CELLS} in one go')
    kind = _text(data.get('kind'), 20) or 'box'
    if kind not in KINDS:
        raise ValueError(f'Kind must be one of {", ".join(KINDS)}')
    style = 'grid' if data.get('style') == 'grid' else 'numbers'
    prefix = _text(data.get('prefix'), 40) or KINDS[kind].split(' or ')[0]

    with db.connect() as conn:
        place = _place_row(conn, place_id)
        parent = _editable(person, conn, place['map_id'])
        if place['kind'] not in STORAGE:
            raise ValueError('Only somewhere that holds things can have a map of its inside')
        if _inside_maps(conn, [place_id]).get(place_id):
            raise ValueError(f'“{place["name"]}” already has a map of its inside')

    labels = grid_labels(rows, cols, style, prefix)
    img = plans.grid(rows, cols, labels, place['name'])
    shapes = plans.grid_shapes(rows, cols, img.width, img.height)
    name = _text(data.get('name'), 120) or INSIDE_NAMES.get(place['kind'], 'Inside')
    map_id = plans.new_id()
    with db.connect() as conn:
        _save(conn, img, map_id)
        conn.execute('INSERT INTO maps (id, lab_id, name, width, height, source_name, suggestions, '
                     'inside_of, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                     (map_id, parent['lab_id'], name, img.width, img.height, '', '[]', place_id,
                      person.username))
        for label, shape in zip(labels, shapes):
            conn.execute('INSERT INTO places (id, map_id, kind, name, room, shape, created_by, updated_by) '
                         'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                         (plans.new_id(), map_id, kind, label, place['name'], json.dumps(shape),
                          person.username, person.username))
    return get(person, map_id)


def replace_drawing(person: Person, map_id: str, data: bytes, filename: str, page: int = 0) -> dict:
    """
    A new version of the drawing. The places stay where they were on the page (they are kept as
    fractions of it), so a revision of the same plan needs no re-marking; new suggestions replace old.
    """
    with db.connect() as conn:
        _editable(person, conn, map_id)
    img, suggestions = _read_upload(data, filename, page)
    with db.connect() as conn:
        _save(conn, img, map_id)
        conn.execute('UPDATE maps SET width = ?, height = ?, source_name = ?, suggestions = ?, '
                     "updated_at = strftime('%Y-%m-%d %H:%M:%f', 'now') WHERE id = ?",
                     (img.width, img.height, _text(os.path.basename(filename or ''), 200), json.dumps(suggestions), map_id))
    return get(person, map_id)


def update(person: Person, map_id: str, data: dict) -> dict:
    with db.connect() as conn:
        row = _editable(person, conn, map_id)
        name = _text(data.get('name', row['name']), 120)
        if not name:
            raise ValueError('A map needs a name')
        conn.execute("UPDATE maps SET name = ?, description = ?, updated_at = strftime('%Y-%m-%d %H:%M:%f', 'now') WHERE id = ?",
                     (name, _text(data.get('description', row['description']), 2000), map_id))
    return get(person, map_id)


def _hide_inside_of(conn, place_ids) -> None:
    """A map of the inside of a place goes when the place does: otherwise it could be reached by nothing."""
    ids = list(place_ids)
    while ids:
        marks = ', '.join('?' * len(ids))
        maps = [r['id'] for r in conn.execute(
            f'SELECT id FROM maps WHERE deleted_at IS NULL AND inside_of IN ({marks})', ids)]
        if not maps:
            return
        marks = ', '.join('?' * len(maps))
        conn.execute(f'UPDATE maps SET deleted_at = CURRENT_TIMESTAMP WHERE id IN ({marks})', maps)
        # A rack inside a freezer could have an inside of its own.
        ids = [r['id'] for r in conn.execute(f'SELECT id FROM places WHERE map_id IN ({marks})', maps)]


def delete(person: Person, map_id: str) -> None:
    """Out of sight; the drawing and places stay in the database, for a backup to bring back."""
    with db.connect() as conn:
        row = _map_row(conn, map_id)
        _removable(person, conn, map_id, row['created_by'], 'A map')
        conn.execute("UPDATE maps SET deleted_at = CURRENT_TIMESTAMP WHERE id = ?", (map_id,))
        _hide_inside_of(conn, [r['id'] for r in conn.execute('SELECT id FROM places WHERE map_id = ?', (map_id,))])


# --- suggestions -----------------------------------------------------------------

def take_suggestions(person: Person, map_id: str, ids: List[str], dismiss: bool = False) -> dict:
    """Make the chosen suggestions places (or, dismissing, just drop them)."""
    wanted = set(ids or [])
    with db.connect() as conn:
        row = _editable(person, conn, map_id)
        suggestions = json.loads(row['suggestions'] or '[]')
        chosen = [s for s in suggestions if s['id'] in wanted]
        left = [s for s in suggestions if s['id'] not in wanted]
        if not dismiss:
            for s in chosen:
                conn.execute('INSERT INTO places (id, map_id, kind, name, room, shape, created_by, updated_by) '
                             'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                             (plans.new_id(), map_id, s['kind'], s['name'], s.get('room', ''),
                              json.dumps(s['shape']), person.username, person.username))
        conn.execute('UPDATE maps SET suggestions = ? WHERE id = ?', (json.dumps(left), map_id))
    return get(person, map_id)


# --- places ----------------------------------------------------------------------

def _shape(value) -> dict:
    def num(v):
        f = float(v)
        if not -0.05 <= f <= 1.05:
            raise ValueError('A place must be on the drawing')
        return round(f, 5)
    if not isinstance(value, dict):
        raise ValueError('Draw the place on the map')
    if 'rect' in value:
        if not isinstance(value['rect'], (list, tuple)) or len(value['rect']) != 4:
            raise ValueError('Draw the place on the map')
        x, y, w, h = (num(v) for v in value['rect'])
        if w <= 0 or h <= 0:
            raise ValueError('Draw the place on the map')
        return {'rect': [x, y, w, h]}
    pts = value.get('poly')
    if isinstance(pts, list) and 3 <= len(pts) <= 300:
        # A point that is not a pair failed with an IndexError, which the API turned into a 500.
        if not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in pts):
            raise ValueError('Draw the place on the map')
        return {'poly': [[num(p[0]), num(p[1])] for p in pts]}
    raise ValueError('Draw the place on the map')


def _place_fields(data: dict, old=None) -> dict:
    def pick(key, limit):
        return _text(data[key], limit) if key in data else (old[key] if old is not None else '')
    out = {'name': pick('name', 120), 'room': pick('room', 120), 'resource_id': pick('resource_id', 60),
           'match': pick('match', 500), 'notes': pick('notes', 2000)}
    kind = pick('kind', 20) or 'other'
    if kind not in KINDS:
        raise ValueError(f'Kind must be one of {", ".join(KINDS)}')
    out['kind'] = kind
    if not out['name']:
        raise ValueError('A place needs a name')
    out['shape'] = json.dumps(_shape(data['shape'])) if 'shape' in data else (old['shape'] if old is not None else None)
    if out['shape'] is None:
        raise ValueError('Draw the place on the map')
    return out


def _place_row(conn, place_id: str):
    row = conn.execute('SELECT * FROM places WHERE id = ?', (place_id,)).fetchone()
    if row is None:
        raise NotFound('No such place')
    return row


def _removed(person: Person, conn, place_id: str) -> None:
    """If this was a place someone took off a map they can see, say so; otherwise it is simply not found."""
    gone = conn.execute('SELECT r.*, m.lab_id FROM removed_places r JOIN maps m ON m.id = r.map_id WHERE r.id = ?',
                        (place_id,)).fetchone()
    if gone is not None and can_see(person, gone['lab_id']):
        by = f" by {gone['removed_by']}" if gone['removed_by'] else ''
        raise Removed(f"“{gone['name']}” was taken off the map on {gone['removed_at'][:10]}{by}")


def get_place(person: Person, place_id: str) -> dict:
    with db.connect() as conn:
        if conn.execute('SELECT 1 FROM places WHERE id = ?', (place_id,)).fetchone() is None:
            _removed(person, conn, place_id)
        row = _place_row(conn, place_id)
        try:
            map_row = _seen(person, conn, row['map_id'])
        except NotFound:
            raise NotFound('No such place')
        inside = _inside_maps(conn, [place_id]).get(place_id)
    return place_dict(row, map_row, _lab_names(), inside=inside, person=person, lab_id=map_row['lab_id'])


def add_place(person: Person, map_id: str, data: dict) -> dict:
    fields = _place_fields(data)
    place_id = plans.new_id()
    with db.connect() as conn:
        _editable(person, conn, map_id)
        cols = ['id', 'map_id', 'created_by', 'updated_by', *fields]
        conn.execute(f'INSERT INTO places ({", ".join(cols)}) VALUES ({", ".join("?" * len(cols))})',
                     (place_id, map_id, person.username, person.username, *fields.values()))
    return get_place(person, place_id)


def update_place(person: Person, place_id: str, data: dict) -> dict:
    with db.connect() as conn:
        old = _place_row(conn, place_id)
        _editable(person, conn, old['map_id'])
        fields = _place_fields(data, old)
        sets = ', '.join(f'{k} = ?' for k in fields)
        conn.execute(f"UPDATE places SET {sets}, updated_by = ?, updated_at = strftime('%Y-%m-%d %H:%M:%f', 'now') WHERE id = ?",
                     (*fields.values(), person.username, place_id))
    return get_place(person, place_id)


def delete_place(person: Person, place_id: str) -> None:
    with db.connect() as conn:
        old = _place_row(conn, place_id)
        _removable(person, conn, old['map_id'], old['created_by'], 'A place')
        _hide_inside_of(conn, [place_id])
        conn.execute('INSERT OR REPLACE INTO removed_places (id, map_id, name, removed_by) VALUES (?, ?, ?, ?)',
                     (place_id, old['map_id'], old['name'], person.username))
        conn.execute('DELETE FROM places WHERE id = ?', (place_id,))


def all_places(person: Person, storage_only: bool = False) -> List[dict]:
    """
    Every place on the maps they can see: for Stocks' place picker, and finding a place by name.
    Each carries the way down to it — ["Second floor", "-80 freezer 1", "Tower 3"] — so a box deep
    inside a freezer can be told from the identically named box in the tower beside it.
    """
    labs = _lab_names()
    with db.connect() as conn:
        rows = conn.execute('SELECT p.*, m.name AS map_name, m.lab_id AS map_lab, m.inside_of FROM places p '
                            'JOIN maps m ON m.id = p.map_id WHERE m.deleted_at IS NULL '
                            'ORDER BY m.name COLLATE NOCASE, p.room COLLATE NOCASE, p.name COLLATE NOCASE').fetchall()
        # The name of every place, and the place each map is inside, to walk the way down to a place.
        named = {r['id']: (r['name'], r['inside_of'], r['map_name']) for r in rows}
    out = []
    for r in rows:
        if not can_see(person, r['map_lab']) or (storage_only and r['kind'] not in STORAGE):
            continue
        path, at, top = [], r['inside_of'], r['map_name']
        while at and at in named and len(path) < 12:
            name, up, map_name = named[at]
            path.append(name)
            at, top = up, map_name
        path.reverse()
        d = place_dict(r, person=person, lab_id=r['map_lab'])
        d.update(map=r['map_name'], lab_id=r['map_lab'], lab=labs.get(r['map_lab'], ''),
                 path=path, floor=top)
        out.append(d)
    return out
