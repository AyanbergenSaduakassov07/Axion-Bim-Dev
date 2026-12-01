export type Discipline = "architectural" | "structural" | "MEP";

// shortcut: guesses from names (models and IDS entries carry no discipline field); add one if pilots name files freely.
// letter lookarounds, not \b: container names like XX_AR_B02 join codes with underscores
const WORDS: [Discipline, RegExp][] = [
  ["structural", /struct|(?<![a-z])str(?![a-z])|steel|precast|rebar|конструк|құрылым/i],
  ["MEP", /(?<![a-z])mep(?![a-z])|mechan|plumb|hvac|electr|sanit|duct|pipe|инженерн|вентил|сантех/i],
  ["architectural", /archit|(?<![a-z])(ar|arc|arch)(?![a-z])|архит|сәулет/i],
];

export function discipline(name: string): Discipline | null {
  return WORDS.find(([, re]) => re.test(name))?.[0] ?? null;
}

/** Both names say a discipline and they differ: the pilot ran a structural IDS on every architectural model. */
export function disciplineMismatch(modelName: string, idsName: string): [Discipline, Discipline] | null {
  const m = discipline(modelName);
  const i = discipline(idsName);
  return m && i && m !== i ? [m, i] : null;
}
