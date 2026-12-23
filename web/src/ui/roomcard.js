// Room card: name, category, area, seats, nearest way out + actions.
const KIND_LABEL = {
  classroom: 'Classroom', lecture_hall: 'Lecture hall', meeting: 'Meeting room', wc: 'Restroom',
  stair: 'Stairwell', external_stair: 'External stair', elevator: 'Elevator', electrical: 'Electrical room',
  data: 'Data room', courtyard: 'Courtyard (open air)', corridor: 'Corridor', lobby: 'Lobby',
  office: 'Office', link: 'Link between the buildings', rotunda: 'Link between the buildings',
};

export function createRoomCard(data, site, { onEnter, evacOf, wayOutName }) {
  const $ = (id) => document.getElementById(id);
  const card = $('room-card');
  let current = null;
  $('card-close').addEventListener('click', () => hide());
  $('card-enter').addEventListener('click', () => current && onEnter(current));

  function hide() { card.hidden = true; current = null; }
  return {
    get space() { return current; },
    show(space) {
      current = space;
      $('card-name').textContent = space.name;
      const kind = KIND_LABEL[space.kind] || space.kind;
      if (!site.campus) $('card-cat').textContent = `${kind} · ${space.category}`;
      else if (site.isLink(space)) $('card-cat').textContent = `${kind} · estimated, not on the plaques`;
      else $('card-cat').textContent = `${kind} · ${site.buildingName(space.building)}`;
      $('card-area').textContent = `${Math.round(space.area_m2)} m²`;
      $('card-seats').textContent = space.seats ? String(space.seats) : '—';
      const e = evacOf(space.name);
      $('card-exit').textContent = e ? `${site.campus ? wayOutName(e.way_out) : e.way_out} · ${e.walk_m.toFixed(1)} m` : '—';
      card.hidden = false;
    },
    hide,
  };
}
