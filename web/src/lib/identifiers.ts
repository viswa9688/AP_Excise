export function formatPhone(value: string): string {
  let digits = value.replace(/\D/g, "").replace(/^0+/, "");
  if (digits.startsWith("91") && digits.length > 10) {
    digits = digits.slice(2);
  }
  if (digits.length > 10) {
    digits = digits.slice(-10);
  }
  if (digits.length === 10) {
    return `${digits.slice(0, 5)} ${digits.slice(5)}`;
  }
  return value.trim();
}

export function formatVehicle(value: string): string {
  const compact = value.replace(/\s+/g, "").toUpperCase();
  return compact || value.trim();
}
