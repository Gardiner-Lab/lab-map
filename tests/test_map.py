import io

from PIL import Image


def upload(client, data, name='plan.pdf', lab='1', title='Floor 3'):
    return client.post('/api/maps', data={'lab_id': lab, 'name': title, 'file': (io.BytesIO(data), name)},
                       content_type='multipart/form-data')


def test_suggestions_from_pdf_labels(client, plan_pdf):
    res = upload(client.as_user('ann'), plan_pdf)
    assert res.status_code == 201, res.json
    m = res.json['map']
    kinds = sorted(s['kind'] for s in m['suggestions'])
    assert kinds == ['freezer80', 'fridge']
    fridge = next(s for s in m['suggestions'] if s['kind'] == 'fridge')
    # The outline drawn round the label, not the room round it: 40 of 600 points wide.
    x, y, w, h = fridge['shape']['rect']
    assert abs(w - 40 / 600) < 0.01 and abs(h - 40 / 400) < 0.015
    assert abs(x - 100 / 600) < 0.01
    assert fridge['room'] == 'B7/B8 (03.6.077)'


def test_picture_upload_has_no_suggestions(client):
    buf = io.BytesIO()
    Image.new('RGB', (800, 500), 'white').save(buf, 'PNG')
    res = upload(client.as_user('ann'), buf.getvalue(), 'plan.png')
    assert res.status_code == 201
    assert res.json['map']['suggestions'] == [] and res.json['map']['width'] == 800


def test_rubbish_is_refused(client):
    res = upload(client.as_user('ann'), b'not a plan', 'plan.txt')
    assert res.status_code == 400


def test_the_labs_own_people_add_maps(client, plan_pdf):
    assert upload(client.as_user('bob'), plan_pdf).status_code == 201, 'a member, not a lab admin'
    assert upload(client.as_user('cat'), plan_pdf, lab='1').status_code == 403, 'another lab'
    assert upload(client.as_user('root'), plan_pdf, lab='1').status_code == 403, 'an administrator in no lab'


def test_maps_are_the_labs_own(client, plan_pdf):
    map_id = upload(client.as_user('ann'), plan_pdf).json['map']['id']
    assert [m['id'] for m in client.as_user('bob').get('/api/maps').json['maps']] == [map_id]
    assert client.as_user('cat').get('/api/maps').json['maps'] == []
    assert client.as_user('cat').get(f'/api/maps/{map_id}').status_code == 404
    assert client.as_user('cat').get(f'/plans/{map_id}.png').status_code == 404
    assert client.as_user('bob').get(f'/plans/{map_id}.png').status_code == 200
    # A member draws on it, but did not make it, so cannot delete it.
    m = client.as_user('bob').get(f'/api/maps/{map_id}').json['map']
    assert m['can_edit'] and not m['can_remove'] and m['created_by'] == 'ann'


def test_places_from_suggestions_and_drawn(client, plan_pdf):
    ann = client.as_user('ann')
    as_ann = lambda: client.as_user('ann')
    m = upload(as_ann(), plan_pdf).json['map']
    fridge = next(s for s in m['suggestions'] if s['kind'] == 'fridge')
    m = as_ann().post(f"/api/maps/{m['id']}/suggestions", json={'ids': [fridge['id']]}).json['map']
    assert [p['name'] for p in m['places']] == ['Fridge'] and len(m['suggestions']) == 1
    m = as_ann().post(f"/api/maps/{m['id']}/suggestions", json={'ids': [m['suggestions'][0]['id']], 'dismiss': True}).json['map']
    assert m['suggestions'] == [] and len(m['places']) == 1

    res = as_ann().post(f"/api/maps/{m['id']}/places", json={
        'name': 'Confocal', 'kind': 'equipment', 'resource_id': 'abc', 'shape': {'poly': [[.1, .1], [.2, .1], [.2, .2]]}})
    assert res.status_code == 201
    place = res.json['place']
    assert place['resource_id'] == 'abc' and not place['storage']

    assert client.as_user('bob').put(f"/api/places/{place['id']}", json={'notes': 'bob was here'}).status_code == 200, 'a member corrects it'
    assert client.as_user('cat').put(f"/api/places/{place['id']}", json={'name': 'y'}).status_code == 404, 'another lab'
    res = as_ann().put(f"/api/places/{place['id']}", json={'shape': {'rect': [.3, .3, .1, .1]}})
    assert res.json['place']['shape'] == {'rect': [.3, .3, .1, .1]} and res.json['place']['name'] == 'Confocal'

    # Stocks' picker: storage places only, with their map.
    picked = client.as_user('bob').get('/api/places?storage=1').json['places']
    assert [(p['name'], p['map'], p['lab']) for p in picked] == [('Fridge', 'Floor 3', 'Plant Lab')]
    assert client.as_user('cat').get('/api/places').json['places'] == []
    assert client.as_user('cat').get(f"/api/places/{place['id']}").status_code == 404

    assert as_ann().delete(f"/api/places/{place['id']}").status_code == 200


def test_bad_places_refused(client, plan_pdf):
    ann = client.as_user('ann')
    as_ann = lambda: client.as_user('ann')
    map_id = upload(as_ann(), plan_pdf).json['map']['id']
    for body in ({'name': 'x', 'kind': 'fridge'}, {'name': '', 'kind': 'fridge', 'shape': {'rect': [0, 0, .1, .1]}},
                 {'name': 'x', 'kind': 'spaceship', 'shape': {'rect': [0, 0, .1, .1]}},
                 {'name': 'x', 'kind': 'fridge', 'shape': {'rect': [5, 0, .1, .1]}},
                 {'name': 'x', 'kind': 'fridge', 'shape': {'poly': [[0, 0], [1, 1]]}}):
        assert as_ann().post(f'/api/maps/{map_id}/places', json=body).status_code == 400, body


def test_new_drawing_keeps_places(client, plan_pdf):
    ann = client.as_user('ann')
    as_ann = lambda: client.as_user('ann')
    m = upload(as_ann(), plan_pdf).json['map']
    as_ann().post(f"/api/maps/{m['id']}/suggestions", json={'ids': [s['id'] for s in m['suggestions']]})
    res = as_ann().post(f"/api/maps/{m['id']}/drawing", data={'file': (io.BytesIO(plan_pdf), 'v2.pdf')},
                   content_type='multipart/form-data')
    assert res.status_code == 200
    assert len(res.json['map']['places']) == 2 and res.json['map']['source_name'] == 'v2.pdf'


def test_deleted_map_is_gone(client, plan_pdf):
    ann = client.as_user('ann')
    as_ann = lambda: client.as_user('ann')
    map_id = upload(as_ann(), plan_pdf).json['map']['id']
    assert client.as_user('bob').delete(f'/api/maps/{map_id}').status_code == 403, 'bob did not make it'
    assert as_ann().delete(f'/api/maps/{map_id}').status_code == 200
    assert as_ann().get('/api/maps').json['maps'] == []


def test_signed_out(client):
    assert client.get('/api/maps').status_code == 401
    assert client.get('/').status_code == 302
    assert client.get('/health').json['status'] == 'healthy'


def test_the_drawing_is_kept_in_the_database_and_cached(client, plan_pdf):
    ann = client.as_user('ann')
    map_id = upload(ann, plan_pdf).json['map']['id']
    full = client.as_user('bob').get(f'/plans/{map_id}.png')
    small = client.as_user('bob').get(f'/plans/{map_id}-overview.png')
    assert full.status_code == 200 and full.data[:8] == b'\x89PNG\r\n\x1a\n'
    assert small.status_code == 200 and len(small.data) < len(full.data)
    again = client.as_user('bob').get(f'/plans/{map_id}.png', headers={'If-None-Match': full.headers['ETag']})
    assert again.status_code == 304


def _picture(w=900, h=600):
    buf = io.BytesIO()
    Image.new('RGB', (w, h), 'white').save(buf, 'PNG')
    return buf.getvalue()


def _inside(client, place_id, data=None, name='freezer.png', title=''):
    return client.post(f'/api/places/{place_id}/inside',
                       data={'name': title, 'file': (io.BytesIO(data or _picture()), name)},
                       content_type='multipart/form-data')


def _a_freezer(client, plan_pdf):
    """A floor plan with one freezer marked on it; returns (map, place)."""
    m = upload(client.as_user('ann'), plan_pdf).json['map']
    place = client.as_user('ann').post(f"/api/maps/{m['id']}/places", json={
        'name': '-80 freezer 1', 'kind': 'freezer80', 'shape': {'rect': [.1, .1, .1, .1]}}).json['place']
    return m, place


def test_a_freezer_gets_a_map_of_its_inside(client, plan_pdf):
    """A picture of the freezer, marked up with its towers, reached by clicking the freezer."""
    outer, freezer = _a_freezer(client, plan_pdf)
    assert freezer['inside_map_id'] is None and freezer['can_have_inside']

    res = _inside(client.as_user('ann'), freezer['id'], title='Towers')
    assert res.status_code == 201, res.json
    inside = res.json['map']
    assert inside['name'] == 'Towers' and inside['inside_of'] == freezer['id']
    assert inside['inside_of_place']['name'] == '-80 freezer 1'
    assert inside['inside_of_place']['map_id'] == outer['id'], 'the way back out'
    assert inside['lab_id'] == outer['lab_id'], "the inside belongs to the freezer's lab"

    # Towers are drawn on it as places, and hold stocks like any other place.
    tower = client.as_user('ann').post(f"/api/maps/{inside['id']}/places", json={
        'name': 'Tower 3', 'kind': 'rack', 'match': 'tower 3', 'shape': {'rect': [.5, .1, .2, .8]}}).json['place']
    assert tower['storage'] and tower['kind'] == 'rack'

    # The freezer now says where its inside is, so the page can offer it.
    again = client.as_user('bob').get(f"/api/places/{freezer['id']}").json['place']
    assert again['inside_map_id'] == inside['id']
    on_map = next(p for p in client.as_user('bob').get(f"/api/maps/{outer['id']}").json['map']['places']
                  if p['id'] == freezer['id'])
    assert on_map['inside_map_id'] == inside['id']


def test_an_inside_map_is_not_in_the_list_of_maps(client, plan_pdf):
    """It is reached through its freezer; the chooser stays a list of floor plans."""
    outer, freezer = _a_freezer(client, plan_pdf)
    inside = _inside(client.as_user('ann'), freezer['id']).json['map']
    listed = [m['id'] for m in client.as_user('ann').get('/api/maps').json['maps']]
    assert listed == [outer['id']] and inside['id'] not in listed
    # It is still a map, so it opens, and its lab's members may see it.
    assert client.as_user('bob').get(f"/api/maps/{inside['id']}").status_code == 200
    assert client.as_user('cat').get(f"/api/maps/{inside['id']}").status_code == 404


def test_one_inside_per_place_and_only_where_things_are_kept(client, plan_pdf):
    outer, freezer = _a_freezer(client, plan_pdf)
    assert _inside(client.as_user('ann'), freezer['id']).status_code == 201
    again = _inside(client.as_user('ann'), freezer['id'])
    assert again.status_code == 400 and 'already has' in again.json['error']

    machine = client.as_user('ann').post(f"/api/maps/{outer['id']}/places", json={
        'name': 'Confocal', 'kind': 'equipment', 'shape': {'rect': [.3, .3, .1, .1]}}).json['place']
    assert not machine['can_have_inside']
    refused = _inside(client.as_user('ann'), machine['id'])
    assert refused.status_code == 400 and 'holds things' in refused.json['error']
    assert _inside(client.as_user('bob'), freezer['id']).status_code == 400, 'a member may, but one exists'


def test_the_inside_goes_when_its_place_does(client, plan_pdf):
    """Otherwise the map would be left with nothing that reaches it."""
    outer, freezer = _a_freezer(client, plan_pdf)
    inside = _inside(client.as_user('ann'), freezer['id']).json['map']
    rack = client.as_user('ann').post(f"/api/maps/{inside['id']}/places", json={
        'name': 'Tower 3', 'kind': 'rack', 'shape': {'rect': [.5, .1, .2, .8]}}).json['place']
    deeper = _inside(client.as_user('ann'), rack['id'], title='Boxes').json['map']

    assert client.as_user('ann').delete(f"/api/places/{freezer['id']}").status_code == 200
    assert client.as_user('ann').get(f"/api/maps/{inside['id']}").status_code == 404
    assert client.as_user('ann').get(f"/api/maps/{deeper['id']}").status_code == 404, 'all the way down'


def test_deleting_a_floor_plan_takes_its_insides_with_it(client, plan_pdf):
    outer, freezer = _a_freezer(client, plan_pdf)
    inside = _inside(client.as_user('ann'), freezer['id']).json['map']
    assert client.as_user('ann').delete(f"/api/maps/{outer['id']}").status_code == 200
    assert client.as_user('ann').get(f"/api/maps/{inside['id']}").status_code == 404


def test_a_tower_is_divided_into_boxes_without_a_picture(client, plan_pdf):
    """No one photographs the inside of a tower: it is ten boxes, so the map draws them itself."""
    outer, freezer = _a_freezer(client, plan_pdf)
    towers = _inside(client.as_user('ann'), freezer['id'], title='Towers').json['map']
    tower = client.as_user('ann').post(f"/api/maps/{towers['id']}/places", json={
        'name': 'Tower 3', 'kind': 'rack', 'shape': {'rect': [.5, .1, .2, .8]}}).json['place']

    res = client.as_user('ann').post(f"/api/places/{tower['id']}/inside/grid",
                                     json={'name': 'Boxes', 'rows': 10, 'cols': 1, 'kind': 'box', 'prefix': 'Box'})
    assert res.status_code == 201, res.json
    boxes = res.json['map']
    assert boxes['name'] == 'Boxes' and boxes['inside_of'] == tower['id']
    named = sorted((p['name'] for p in boxes['places']), key=lambda n: int(n.split()[1]))
    assert named == [f'Box {n}' for n in range(1, 11)]
    assert all(p['kind'] == 'box' and p['storage'] and p['room'] == 'Tower 3' for p in boxes['places'])
    # Each box is its own patch of the drawing, stacked and not overlapping.
    tops = sorted(p['shape']['rect'][1] for p in boxes['places'])
    assert len(set(tops)) == 10 and tops == sorted(tops)

    # The way back out runs the whole way: floor, freezer, tower.
    assert [s['name'] for s in boxes['trail']] == ['-80 freezer 1', 'Tower 3']
    assert boxes['trail'][0]['map_name'] == 'Floor 3'


def test_a_grid_can_be_lettered_and_is_bounded(client, plan_pdf):
    outer, freezer = _a_freezer(client, plan_pdf)
    grid = client.as_user('ann').post(f"/api/places/{freezer['id']}/inside/grid",
                                      json={'rows': 2, 'cols': 3, 'style': 'grid', 'kind': 'box'}).json['map']
    assert [p['name'] for p in grid['places']] == ['A1', 'A2', 'A3', 'B1', 'B2', 'B3']

    _, other = _a_freezer(client, plan_pdf)
    for body in ({'rows': 0, 'cols': 1}, {'rows': 60, 'cols': 1}, {'rows': 5, 'cols': 40},
                 {'rows': 50, 'cols': 20}, {'rows': 2, 'cols': 2, 'kind': 'spaceship'}):
        res = client.as_user('ann').post(f"/api/places/{other['id']}/inside/grid", json=body)
        assert res.status_code == 400, body
    assert client.as_user('cat').post(f"/api/places/{other['id']}/inside/grid",
                                      json={'rows': 2, 'cols': 1}).status_code == 404, 'another lab'


def test_a_place_knows_the_way_down_to_it(client, plan_pdf):
    """Stocks' picker and its link need to tell "Box 3" in one tower from "Box 3" in the next."""
    outer, freezer = _a_freezer(client, plan_pdf)
    towers = _inside(client.as_user('ann'), freezer['id'], title='Towers').json['map']
    tower = client.as_user('ann').post(f"/api/maps/{towers['id']}/places", json={
        'name': 'Tower 3', 'kind': 'rack', 'shape': {'rect': [.5, .1, .2, .8]}}).json['place']
    client.as_user('ann').post(f"/api/places/{tower['id']}/inside/grid",
                               json={'rows': 4, 'cols': 1, 'kind': 'box', 'prefix': 'Box'})

    places = {p['name']: p for p in client.as_user('bob').get('/api/places?storage=1').json['places']}
    assert places['Box 3']['path'] == ['-80 freezer 1', 'Tower 3']
    assert places['Box 3']['floor'] == 'Floor 3', 'the plan the whole way up'
    assert places['Tower 3']['path'] == ['-80 freezer 1']
    assert places['-80 freezer 1']['path'] == [], 'a place on the floor plan is not inside anything'


def test_the_drawing_is_shaped_like_the_thing(client, plan_pdf):
    """Towers stand side by side and shelves stack: a grid of one row is not a row of flat boxes."""
    from app import plans
    tall_w, tall_h = plans.cell_size(1, 5)          # five towers across
    flat_w, flat_h = plans.cell_size(5, 1)          # five shelves down
    square_w, square_h = plans.cell_size(9, 9)      # a box's positions
    assert tall_h > tall_w and flat_w > flat_h and square_w == square_h

    outer, freezer = _a_freezer(client, plan_pdf)
    towers = client.as_user('ann').post(f"/api/places/{freezer['id']}/inside/grid",
                                        json={'rows': 1, 'cols': 5, 'kind': 'rack', 'prefix': 'Tower'}).json['map']
    assert towers['width'] > towers['height'], 'a row of towers is a wide picture'
    # Side by side: same top, each further right than the last.
    rects = sorted((p['shape']['rect'] for p in towers['places']), key=lambda r: r[0])
    assert len({r[1] for r in rects}) == 1 and [r[0] for r in rects] == sorted(r[0] for r in rects)


def test_anyone_in_the_lab_draws_but_only_its_maker_or_a_lab_admin_removes(client, plan_pdf):
    """A map nobody may correct goes stale; a map anyone may delete is not safe either."""
    ann, bob = client.as_user('ann'), client.as_user('bob')      # ann lab admin, bob member
    map_id = upload(client.as_user('bob'), plan_pdf, title='Bob\'s floor').json['map']['id']

    # Bob made it, so he may change it and take it away; ann may too, as a lab admin.
    mine = client.as_user('bob').get(f'/api/maps/{map_id}').json['map']
    assert mine['can_edit'] and mine['can_remove'] and mine['created_by'] == 'bob'
    assert client.as_user('ann').get(f'/api/maps/{map_id}').json['map']['can_remove'], 'a lab admin may'

    # A place ann draws on bob's map: bob may correct it, but not take it away.
    place = client.as_user('ann').post(f'/api/maps/{map_id}/places', json={
        'name': 'Fridge', 'kind': 'fridge', 'shape': {'rect': [.1, .1, .1, .1]}}).json['place']
    seen = next(p for p in client.as_user('bob').get(f'/api/maps/{map_id}').json['map']['places']
                if p['id'] == place['id'])
    assert seen['created_by'] == 'ann' and not seen['can_remove']
    assert client.as_user('bob').put(f"/api/places/{place['id']}", json={'name': 'Fridge 2'}).status_code == 200
    refused = client.as_user('bob').delete(f"/api/places/{place['id']}")
    assert refused.status_code == 403 and 'whoever added it' in refused.json['error']

    # What bob draws himself, he may take away.
    his = client.as_user('bob').post(f'/api/maps/{map_id}/places', json={
        'name': 'His shelf', 'kind': 'shelf', 'shape': {'rect': [.4, .4, .1, .1]}}).json['place']
    assert his['can_remove']
    assert client.as_user('bob').delete(f"/api/places/{his['id']}").status_code == 200
    # And a lab admin clears up anyone's.
    assert client.as_user('ann').delete(f"/api/places/{place['id']}").status_code == 200
    assert client.as_user('ann').delete(f'/api/maps/{map_id}').status_code == 200


def test_a_link_to_a_place_taken_off_the_map_says_so(client, plan_pdf):
    """
    A place's row went when it was removed, so following a stock's link to it could only say it was
    "not on a map you can see" -- as for another lab's. It now says it was taken off the map, and
    when and by whom; to its own lab only, since to anyone else it was never theirs to see.
    """
    _, freezer = _a_freezer(client, plan_pdf)
    assert client.as_user('ann').delete(f"/api/places/{freezer['id']}").status_code == 200

    res = client.as_user('bob').get(f"/api/places/{freezer['id']}")         # same lab
    assert res.status_code == 410, res.json
    assert 'taken off the map' in res.json['error'] and '-80 freezer 1' in res.json['error'] and 'ann' in res.json['error']
    other = client.as_user('cat').get(f"/api/places/{freezer['id']}")        # another lab
    assert other.status_code == 404 and 'taken off' not in other.json['error']
    # Never there at all: still just not found.
    assert client.as_user('bob').get('/api/places/nosuchplace00').status_code == 404


def test_a_malformed_outline_is_refused_not_a_server_error(client, plan_pdf):
    """A point that is not a pair failed with an IndexError, which reached the browser as a 500."""
    map_id = upload(client.as_user('ann'), plan_pdf).json['map']['id']
    for shape in ({'poly': [[], [], []]}, {'poly': [[0.1], [0.2], [0.3]]}, {'poly': [1, 2, 3]},
                  {'rect': [0.1, 0.1]}, {'rect': 'wide'}):
        res = client.as_user('ann').post(f'/api/maps/{map_id}/places', json={'name': 'x', 'kind': 'fridge', 'shape': shape})
        assert res.status_code == 400, (shape, res.status_code)


def test_the_maps_search_folds_minus_and_degree_signs_as_stocks_does():
    """Typed "-80" or "4C", a place named "−80 °C …" or a kind labelled "4 °C" was not found."""
    from pathlib import Path
    js = Path('app/static/js/map.js').read_text(encoding='utf-8')
    start = js.index('function matches(place)')
    body = js[start:js.index('\n}', start)]
    assert 'fold(state.query)' in body and 'fold(t).includes(q)' in body
    fold = js[js.index('function fold(text)'):start]
    # 'u00b0' is the escape for the degree sign as the source writes it (\u00b0), without its backslash.
    for part in ('DASHES', "normalize('NFKD')", 'u00b0', "replace(/\\s+/g, '')", 'toLowerCase'):
        assert part in fold, part


def test_deleting_a_map_waits_for_its_answer():
    """
    "Delete map" closes the settings dialog, then asks in the same <dialog>. The settings dialog's own
    close event arrived once the question was on screen and answered "no" for whoever was about to
    click, so the map was never deleted and the button on screen did nothing. A close while the
    question is open is not its own.
    """
    from pathlib import Path
    js = Path('app/static/js/map.js').read_text(encoding='utf-8')
    ask = js[js.index('function confirmDialog('):]
    ask = ask[:ask.index('\n}\n')]
    assert 'd.onclose = () => { if (!d.open) resolve(false); };' in ask
    assert 'd.onclose = () => resolve(false);' not in ask


def test_removing_a_place_counts_its_stocks_as_its_panel_does():
    """It counted only stocks naming the place by id, and said "no stocks" of a freezer whose panel listed four."""
    from pathlib import Path
    js = Path('app/static/js/map.js').read_text(encoding='utf-8')
    remove = js[js.index('async function removePlace('):]
    remove = remove[:remove.index('\n}\n')]
    assert 'await stocksAt(place)' in remove
    panel = js[js.index('async function fillStocks('):]
    assert 'await stocksAt(place)' in panel[:panel.index('\n}\n')]



def _make_lab_admin(username, lab_id):
    import os
    import sqlite3
    conn = sqlite3.connect(os.environ['SUITE_DATABASE_PATH'])
    conn.execute("INSERT INTO lab_members VALUES (?, ?, 'lab_lead', 1, '2026-01-03')", (username, lab_id))
    conn.commit()
    conn.close()


def test_an_administrator_has_no_say_over_another_labs_maps(client, plan_pdf):
    """The suite's administrators manage accounts; a lab's maps are its own people's."""
    as_ = client.as_user                                # one client: who it is, is set before each request
    map_id = upload(as_('ann'), plan_pdf).json['map']['id']
    place = as_('ann').post(f'/api/maps/{map_id}/places', json={
        'name': 'Fridge', 'kind': 'fridge', 'shape': {'rect': [.1, .1, .1, .1]}}).json['place']
    for who in ('root', 'chief'):                       # in no lab; a member of lab 2
        me = as_(who).get('/api/me').json
        assert me['person']['role'] == 'member' and 'is_admin' not in me['person']
        assert me['admin_labs'] == [] and all(lab['id'] != '1' for lab in me['my_labs'])
        assert as_(who).get('/api/maps').json['maps'] == []
        assert as_(who).get(f'/api/maps/{map_id}').status_code == 404
        assert as_(who).get(f'/plans/{map_id}.png').status_code == 404
        assert as_(who).get(f"/api/places/{place['id']}").status_code == 404
        assert place['id'] not in [p['id'] for p in as_(who).get('/api/places').json['places']]
        assert upload(as_(who), plan_pdf, lab='1').status_code == 403
        assert as_(who).put(f'/api/maps/{map_id}', json={'name': 'Mine'}).status_code == 404
        assert as_(who).post(f'/api/maps/{map_id}/places', json={
            'name': 'X', 'kind': 'fridge', 'shape': {'rect': [.2, .2, .1, .1]}}).status_code == 404
        assert as_(who).put(f"/api/places/{place['id']}", json={'name': 'Mine'}).status_code == 404
        assert as_(who).delete(f"/api/places/{place['id']}").status_code == 404
        assert as_(who).delete(f'/api/maps/{map_id}').status_code == 404
    assert [m['id'] for m in as_('ann').get('/api/maps').json['maps']] == [map_id]
    # In the lab they belong to, an administrator has what a member has: draws, but removes only their own.
    theirs = upload(as_('cat'), plan_pdf, lab='2').json['map']['id']
    m = as_('chief').get(f'/api/maps/{theirs}').json['map']
    assert m['can_edit'] and not m['can_remove']
    assert as_('chief').put(f'/api/maps/{theirs}', json={'name': 'Floor 3 (east)'}).status_code == 200
    assert as_('chief').delete(f'/api/maps/{theirs}').status_code == 403
    # The lab's lab admins still clear up anyone's.
    assert as_('ann').delete(f"/api/places/{place['id']}").status_code == 200
    assert as_('ann').delete(f'/api/maps/{map_id}').status_code == 200


def test_an_administrator_who_is_a_lab_admin_runs_that_lab_only(client, plan_pdf):
    _make_lab_admin('root', 1)
    as_ = client.as_user
    assert as_('root').get('/api/me').json['person']['role'] == 'lab_admin'
    bobs = upload(as_('bob'), plan_pdf).json['map']['id']
    assert as_('root').get(f'/api/maps/{bobs}').json['map']['can_remove']
    cats = upload(as_('cat'), plan_pdf, lab='2').json['map']['id']
    assert as_('root').get(f'/api/maps/{cats}').status_code == 404
    assert as_('root').delete(f'/api/maps/{cats}').status_code == 404
    assert upload(as_('root'), plan_pdf, lab='2').status_code == 403
    assert as_('root').delete(f'/api/maps/{bobs}').status_code == 200
