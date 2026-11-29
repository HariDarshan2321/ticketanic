const TEAMS: Record<string, string> = {
  guest_comm_de_at: "Guest Communication DE/AT",
  property_management_de: "Property Management DE",
  property_management_lead: "Property Management Lead",
  guest_experience: "Guest Experience",
  central_ops: "Central Ops",
};
const SHORT = new Set(["de", "at", "uk", "ch"]);

export function teamLabel(key: string): string {
  return (
    TEAMS[key] ??
    key
      .split("_")
      .map((w) => (SHORT.has(w) ? w.toUpperCase() : w.charAt(0).toUpperCase() + w.slice(1)))
      .join(" ")
  );
}

export function ownerName(owner: { team: string; person?: string | null }): string {
  return owner.person ?? teamLabel(owner.team);
}
