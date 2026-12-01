export type OpenTab = { href: string; name?: string };

export const TABS_STORAGE = "axiom.workspace-tabs";
const LIMIT = 8;

export function tabKey(href: string): string {
  const [path, search] = href.split("#", 1)[0].split("?", 2);
  const pathname = path.replace(/\/$/, "") || "/";
  const page = /^\/projects\/\d+\/pages$/.test(pathname) && new URLSearchParams(search).get("page");
  return page && /^\d+$/.test(page) ? `${pathname}?page=${page}` : pathname;
}

export function visitTab(tabs: OpenTab[], tab: OpenTab): OpenTab[] {
  const key = tabKey(tab.href);
  const index = tabs.findIndex((item) => tabKey(item.href) === key);
  if (index < 0) return [...tabs, tab].slice(-LIMIT);
  const prior = tabs[index];
  const name = tab.name ?? prior.name;
  if (prior.href === tab.href && prior.name === name) return tabs;
  return tabs.map((item, i) => i === index ? { ...tab, name } : item);
}

export function closeTab(tabs: OpenTab[], key: string, active: string): { tabs: OpenTab[]; active: string | null } {
  const index = tabs.findIndex((item) => tabKey(item.href) === key);
  if (index < 0) return { tabs, active };
  const neighbour = tabs[index + 1] ?? tabs[index - 1];
  return {
    tabs: tabs.filter((_, i) => i !== index),
    active: key === active ? (neighbour ? tabKey(neighbour.href) : null) : active,
  };
}

export function readTabs(raw: string | null): OpenTab[] {
  try {
    const data: unknown = JSON.parse(raw ?? "[]");
    if (!Array.isArray(data)) return [];
    return data.reduce<OpenTab[]>((tabs, item: unknown) => {
      if (typeof item !== "object" || item === null || !("href" in item) || typeof item.href !== "string") return tabs;
      if (!/^\/(?!\/)/.test(item.href) || /[\\\s\u0000-\u001f]/.test(item.href)) return tabs;
      const name = "name" in item && typeof item.name === "string" ? item.name : undefined;
      return visitTab(tabs, { href: item.href, name });
    }, []);
  } catch {
    return [];
  }
}
