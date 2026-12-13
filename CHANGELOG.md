# Changelog

## [Unreleased]

## [0.7.0] - 2026-12-13
### Added
- **Keyboard shortcuts to move between the tools**, for a macropad or the keyboard: Ctrl+Shift+1 to
  Ctrl+Shift+9 open the suite's tools in the order of the icons in the top bar, Ctrl+Shift+0 the suite's front
  page (Control+Shift on a Mac). They work while typing too; each icon's tip shows its shortcut.

## [0.6.0] - 2026-12-12
### Changed
- **The suite's icons in place of typed symbols.** Draw a box, closing a panel and adding a map show Trellis
  Tools' own drawn icons rather than ▭, × and ＋, and the help page shows the same ones. The › between a place's
  parents and the zoom + and − stay text.

## [0.5.0] - 2026-12-11
### Changed
- **An administrator has no extra rights on the Lab Map.** The suite's administrators manage accounts and
  access on the suite's dashboard; here they are like anyone else. They no longer see every lab's maps
  and places, nor upload, draw on, change or remove them, unless they are in that lab. In a lab they
  belong to they have what their role there gives them: anyone in the lab draws its maps, and its lab
  admins may also remove what others added, as before. The page no longer marks an administrator as
  "admin".

## [0.4.1] - 2026-11-29

### Fixed
- **Deleting a map works.** "Delete map" closes the settings and asks in the same dialog; the settings'
  own close arrived once the question was on screen and answered "no" for you, so the map was never
  deleted and the button on screen did nothing. A close while the question is open is no longer taken
  for its answer.
- **The search finds a place however its minus and degree signs are typed.** "4C" or "4 C" found no
  fridge labelled "4 °C", and "-80" found the freezer named "−80 °C freezer 1" only because its kind's
  label happened to say "-80". The search now treats every minus sign alike and ignores degree signs,
  spaces, accents and capitals, as Lab Stocks' search does.
- **A link to a place taken off the map says so**, and when and by whom, to the lab whose map it was.
  The place's row went when it was removed, so a stock's link to it could only say it was "not on a map
  you can see", as of another lab's.
- **Removing a place says what goes with it**: how many stocks are recorded there, counted as its panel
  counts them, and that its map of the inside goes too. It said the same words of an empty shelf and a
  full freezer.
- A place's outline with a point that is not a pair is refused with a message, not a server error.

## [0.4.0] - 2026-11-21

### Changed
- **Anyone in the lab draws its maps; taking something away is kept narrower.** Marking places was a lab
  admin's job, which left the map to be drawn by the people least often at the bench, and a map nobody
  may correct goes stale. Now every member of a lab can add a map, mark places on it, map the inside of a
  freezer, and correct any of it. **Removing** is the exception: a map or a place can be taken away by
  whoever added it, by one of the lab's lab admins, or by an administrator. Where it is not yours to
  remove, the button is replaced by who added it, and the keyboard shortcut says the same.
- Maps and places report `created_by`, and `can_remove` beside `can_edit`, so a page can show only what
  that person may actually do.

## [0.3.0] - 2026-11-21

### Changed
- **Anything that holds things is drawn from how many it has, not from a photograph.** Dividing up was
  offered for towers, cabinets and shelves; it is now the first thing offered for freezers, fridges, cold
  rooms and the rest as well, since hardly any lab has a picture of the inside of its freezer. Each kind
  starts from what it usually is — a −80 as five towers standing side by side, a fridge or a −20 as five
  shelves stacked, a tower as ten boxes, a box as a 9 × 9 grid of positions, lettered A1 downwards — and
  every number can be changed before it is made. Uploading a picture or a PDF is still there, a click away,
  for the ones a lab does have a drawing of.
- **The drawing looks like the thing.** Towers side by side come out tall and narrow, shelves wide and
  shallow, a grid of positions square, rather than every cell the same landscape box.

## [0.2.0] - 2026-11-21

### Added
- **A map of what is inside a freezer, a cabinet or a shelving unit.** A floor plan says which freezer; it
  never said which tower. A freezer, fridge, fridge-freezer, cold room, cabinet, shelf or rack can now have a
  map of its own: a lab admin clicks it and chooses **Add a map of the inside**, uploads a photograph of it
  with the door open, a drawing, or the rack plan from its maker, and draws a box round each tower, rack or
  shelf — the same marking up as a floor plan, including the words that find what Lab Stocks keeps there, so
  a tower lists its tubes without any record being re-filed. Clicking the freezer on the floor plan then
  offers **Open the inside**, and a line above the map leads back out to the place and the floor it is on.
  It goes as deep as a lab needs: a freezer of towers, a tower of boxes.
- **Dividing something up, instead of photographing it.** Nobody has a picture of the inside of a tower, so
  for a rack, a cabinet or a shelf the dialog offers to divide it: say how many boxes or shelves, and the
  drawing is made here with each one marked, named and ready to hold stocks. Numbered down the tower
  (*Box 1 … Box 10*) or lettered across a grid (*A1 … B3*). Uploading a picture is still there for the
  freezer itself, where a photograph of the open door is what a lab actually has.
- **Three kinds of place for what lives inside one**: rack or tower, drawer, and box. All hold stocks.

### Changed
- The list of maps at the top left is the floor plans. A map of an inside is reached through the place it is
  inside, not from that list, so the list stays short; a link to one still opens it.
- Removing a place, or a whole map, removes the maps of the insides below it, which nothing could reach
  otherwise. As with a map, they are hidden rather than erased, so a backup can bring them back.
- The list beside the map reads numbers as numbers, so a tower's boxes run 1, 2, … 10 rather than 1, 10, 2.
- `GET /api/places` gives each place the way down to it (`path`, and `floor` for the plan it is on), so Lab
  Stocks can tell one tower's "Box 3" from the next one's, in its place picker and on its link.

## [0.1.1] - 2026-11-20

### Changed
- The buttons use the suite's own icons, as the other tools do, not emoji: Change and Edit this map a pencil,
  Link a link, Book it a calendar, Map settings a gear.

## [0.1.0] - 2026-11-20

First version: per-lab floor plans from a PDF or picture, places suggested from a PDF's equipment labels,
drawn boxes and outlines, stocks kept in a place (Lab Stocks), today's bookings and booking a machine (Booking),
links to a place (#place=<id>).
