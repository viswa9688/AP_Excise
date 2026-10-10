const EN_MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

const TE_MONTHS = [
  "జన",
  "ఫిబ్ర",
  "మార్చి",
  "ఏప్రి",
  "మే",
  "జూన్",
  "జులై",
  "ఆగ",
  "సెప్టె",
  "అక్టో",
  "నవం",
  "డిసె",
];

const CALENDAR =
  /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?$/;

const CALENDAR_IN_TEXT =
  /(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?/g;

type Calendar = {
  year: number;
  month: number;
  day: number;
  hours?: number;
  minutes?: number;
  dateOnly: boolean;
};

export function formatWhen(value: string | null, language: string): string {
  if (!value) {
    return "";
  }
  const calendar = readCalendar(value);
  if (calendar?.dateOnly) {
    return renderCalendar(calendar, language, false);
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  const months = monthNames(language);
  const hours = String(date.getHours()).padStart(2, "0");
  const minutes = String(date.getMinutes()).padStart(2, "0");
  return `${date.getDate()} ${months[date.getMonth()]} ${date.getFullYear()}, ${hours}:${minutes}`;
}

export function formatRecorded(value: string | null, language: string): string {
  if (!value) {
    return "";
  }
  const calendar = readCalendar(value.trim());
  if (!calendar) {
    return value;
  }
  return renderCalendar(calendar, language, true);
}

export function formatDatesInText(value: string, language: string): string {
  return value.replace(CALENDAR_IN_TEXT, (match) => formatRecorded(match, language));
}

function readCalendar(value: string): Calendar | null {
  const match = CALENDAR.exec(value.trim());
  if (!match) {
    return null;
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) {
    return null;
  }
  if (match[4] === undefined) {
    return { year, month, day, dateOnly: true };
  }
  const hours = Number(match[4]);
  const minutes = Number(match[5]);
  const seconds = match[6] === undefined ? 0 : Number(match[6]);
  if (hours > 23 || minutes > 59 || seconds > 59) {
    return null;
  }
  return {
    year,
    month,
    day,
    hours,
    minutes,
    dateOnly: hours === 0 && minutes === 0 && seconds === 0,
  };
}

function renderCalendar(value: Calendar, language: string, withTime: boolean): string {
  const date = `${value.day} ${monthNames(language)[value.month - 1]} ${value.year}`;
  if (!withTime || value.dateOnly || value.hours === undefined || value.minutes === undefined) {
    return date;
  }
  const hours = String(value.hours).padStart(2, "0");
  const minutes = String(value.minutes).padStart(2, "0");
  return `${date}, ${hours}:${minutes}`;
}

function monthNames(language: string): string[] {
  return language.startsWith("te") ? TE_MONTHS : EN_MONTHS;
}
