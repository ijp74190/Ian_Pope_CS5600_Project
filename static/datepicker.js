// Calendar picker for date and date/time fields, with month and year drop-downs.
// The fields stay ordinary text boxes, so a value can also be typed, and the
// server checks it either way.
(() => {
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
                  'August', 'September', 'October', 'November', 'December'];
  const FIRST_YEAR = 1900;
  const FUTURE_YEARS = 10;
  const pad = (number, width = 2) => String(number).padStart(width, '0');

  // Months count from 0. Unlike new Date(y, m, d), this keeps years below 100.
  function makeDate(year, month, day) {
    const date = new Date(2000, 0, 1);
    date.setFullYear(year, month, day);
    return date;
  }

  // Read MM/DD/YYYY or YYYY-MM-DD, optionally followed by a time. Null if unreadable.
  function parse(text) {
    const match = text.trim().match(
      /^(?:(\d{1,2})\/(\d{1,2})\/(\d{4})|(\d{4})-(\d{1,2})-(\d{1,2}))(?:\s+(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([ap]m)?)?$/i);
    if (!match) return null;
    const year = Number(match[3] || match[4]);
    const month = Number(match[1] || match[5]) - 1;
    const day = Number(match[2] || match[6]);
    const date = makeDate(year, month, day);
    if (date.getMonth() !== month || date.getDate() !== day) return null;

    let time = null;
    if (match[7] !== undefined) {
      let hour = Number(match[7]);
      const half = (match[10] || '').toUpperCase();
      if (half) {
        if (hour < 1 || hour > 12) return null;
        hour = (hour % 12) + (half === 'PM' ? 12 : 0);
      }
      const minute = Number(match[8]);
      const second = Number(match[9] || 0);
      if (hour > 23 || minute > 59 || second > 59) return null;
      time = { hour, minute, second };
    }
    return { date: { year, month, day }, time };
  }

  function format(date, time) {
    let text = `${pad(date.month + 1)}/${pad(date.day)}/${pad(date.year, 4)}`;
    if (time) {
      const seconds = time.second ? `:${pad(time.second)}` : '';
      text += ` ${pad(time.hour % 12 || 12)}:${pad(time.minute)}${seconds}`;
      text += time.hour < 12 ? ' AM' : ' PM';
    }
    return text;
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function button(text, onClick, className) {
    const node = element('button', className, text);
    node.type = 'button'; // never submits the form
    node.addEventListener('click', onClick);
    return node;
  }

  // options is a list of [value, text] pairs.
  function fill(select, options, value) {
    select.replaceChildren(...options.map(([v, text]) => new Option(text, v)));
    select.value = value;
  }

  function dropdown(label, onChange) {
    const select = element('select');
    select.setAttribute('aria-label', label);
    select.addEventListener('change', onChange);
    return select;
  }

  function attach(input) {
    const withTime = input.dataset.picker === 'datetime';
    const field = element('div', 'date-field');
    const row = element('div', 'date-row');
    const panel = element('div', 'picker');
    panel.hidden = true;
    input.before(field);
    const toggle = button('Choose', () => (panel.hidden ? open() : close()));
    toggle.setAttribute('aria-expanded', 'false');
    row.append(input, toggle);
    field.append(row, panel);

    let selected; // {year, month, day}, or null if no date is chosen
    let time;     // {hour, minute, second}, or null for date-only fields
    let view;     // {year, month} shown in the calendar

    const monthList = dropdown('Month', () => show(view.year, Number(monthList.value)));
    const yearList = dropdown('Year', () => show(Number(yearList.value), view.month));
    const header = element('div', 'picker-row');
    header.append(button('‹', () => show(view.year, view.month - 1)), monthList, yearList,
                  button('›', () => show(view.year, view.month + 1)));
    header.firstChild.setAttribute('aria-label', 'Previous month');
    header.lastChild.setAttribute('aria-label', 'Next month');
    const days = element('div', 'picker-days');
    panel.append(header, days);

    const hourList = dropdown('Hour', changeTime);
    const minuteList = dropdown('Minute', changeTime);
    const halfList = dropdown('AM or PM', changeTime);
    if (withTime) {
      const clock = element('div', 'picker-row');
      clock.append(element('span', '', 'Time'), hourList, element('span', '', ':'),
                   minuteList, halfList);
      panel.append(clock);
    }

    const footer = element('div', 'picker-row');
    footer.append(button(withTime ? 'Now' : 'Today', chooseNow),
                  button('Clear', () => { input.value = ''; close(); }),
                  button('Done', close));
    panel.append(footer);

    function clockNow() {
      const now = new Date();
      return { hour: now.getHours(), minute: now.getMinutes(), second: 0 };
    }

    function today() {
      const now = new Date();
      return { year: now.getFullYear(), month: now.getMonth(), day: now.getDate() };
    }

    // Set the calendar to match whatever is in the text box.
    function load() {
      const value = parse(input.value);
      selected = value ? value.date : null;
      time = withTime ? (value && value.time) || clockNow() : null;
      if (withTime) {
        const range = (from, to) => Array.from({ length: to - from + 1 }, (_, i) => from + i);
        fill(hourList, range(1, 12).map(h => [h, pad(h)]), time.hour % 12 || 12);
        fill(minuteList, range(0, 59).map(m => [m, pad(m)]), time.minute);
        fill(halfList, [['AM', 'AM'], ['PM', 'PM']], time.hour < 12 ? 'AM' : 'PM');
      }
      const start = selected || today();
      show(start.year, start.month);
    }

    // Draw one month. A month of -1 or 12 rolls into the neighbouring year.
    function show(year, month) {
      const first = makeDate(year, month, 1);
      view = { year: first.getFullYear(), month: first.getMonth() };
      fill(monthList, MONTHS.map((name, i) => [i, name]), view.month);

      const from = Math.min(FIRST_YEAR, view.year);
      const to = Math.max(today().year + FUTURE_YEARS, view.year);
      const years = Array.from({ length: to - from + 1 }, (_, i) => [from + i, from + i]);
      fill(yearList, years, view.year);

      days.replaceChildren(...['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa']
        .map(name => element('span', 'weekday', name)));
      for (let i = 0; i < first.getDay(); i++) days.append(element('span'));
      const length = makeDate(view.year, view.month + 1, 0).getDate();
      const now = today();
      for (let day = 1; day <= length; day++) {
        const matches = other => other && other.year === view.year
          && other.month === view.month && other.day === day;
        const cell = button(day, () => choose({ ...view, day }), 'day');
        if (matches(now)) cell.classList.add('today');
        if (matches(selected)) cell.classList.add('selected');
        cell.setAttribute('aria-pressed', String(Boolean(matches(selected))));
        days.append(cell);
      }
    }

    function write() {
      input.value = format(selected, time);
    }

    function choose(date) {
      selected = date;
      write();
      if (!withTime) { close(); return; }
      show(date.year, date.month); // stay open so the time can be set
      days.querySelector('.selected').focus();
    }

    function changeTime() {
      time = {
        hour: (Number(hourList.value) % 12) + (halfList.value === 'PM' ? 12 : 0),
        minute: Number(minuteList.value),
        second: 0,
      };
      if (selected) write(); // otherwise applied when a day is clicked
    }

    function chooseNow() {
      if (withTime) {
        selected = today();
        time = clockNow();
        write();
        load();
      } else {
        choose(today());
      }
    }

    function open() {
      load();
      panel.hidden = false;
      toggle.setAttribute('aria-expanded', 'true');
    }

    function close() {
      const hadFocus = panel.contains(document.activeElement);
      panel.hidden = true;
      toggle.setAttribute('aria-expanded', 'false');
      if (hadFocus) toggle.focus();
    }

    input.addEventListener('click', () => { if (panel.hidden) open(); });
    input.addEventListener('input', () => { if (!panel.hidden && parse(input.value)) load(); });
    field.addEventListener('keydown', event => { if (event.key === 'Escape') close(); });
    document.addEventListener('pointerdown', event => {
      if (!field.contains(event.target)) close();
    });
  }

  document.querySelectorAll('input[data-picker]').forEach(attach);
})();
