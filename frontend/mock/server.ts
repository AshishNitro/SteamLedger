import { randomUUID } from "node:crypto";
import type {
  Column, ColumnInput, DeviationDetail, EventInput, ListedRun, LoginInput, MappingInput, PlantEvent, PlantFile, Quality, ReviewInput, Rules,
  RuleSetInput, Run, RunSummary, Setup, SiteInput, Tag, Trends,
} from "../src/api/types";
import * as plant from "./plant.ts";
import { firstRules, meta } from "./reference.ts";

const HOUR = 3_600_000;
const dataStart = plant.iso(plant.dataStart);
const dataEnd = plant.iso(plant.dataEnd);
const now = () => new Date().toISOString();
const parse = <T>(body: Buffer) => JSON.parse(body.toString("utf8")) as T;
const user = { id: "u1", email: "engineer@demo.example", name: "Demo Engineer", organization: "Demo Chemicals" };

class MockError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

const tagRows: [string, string, string, string, string][] = [
  ["FI-2101.PV", "Feed to column C-201", "kg/h", "feed_flow", "kg/h"],
  ["FI-2102.PV", "Distillate to tank", "kg/h", "distillate_flow", "kg/h"],
  ["FI-2103.PV", "Bottoms to effluent", "kg/h", "bottoms_flow", "kg/h"],
  ["FI-2104.PV", "Reflux flow", "kg/h", "reflux_flow", "kg/h"],
  ["FI-2105.PV", "LP steam to reboiler E-203", "t/h", "steam_flow", "t/h"],
  ["PI-2102.PV", "Column top pressure", "bara", "column_pressure", "bar"],
  ["PDI-2103.PV", "Column differential pressure", "mbar", "column_dp", "mbar"],
  ["TI-2110.PV", "Column top temperature", "degC", "top_temperature", "degC"],
  ["TI-2111.PV", "Column bottom temperature", "degC", "bottom_temperature", "degC"],
  ["TI-2112.PV", "Feed temperature after preheater", "degC", "feed_temperature", "degC"],
  ["TI-2114.PV", "Reboiler condensate temperature", "degC", "condensate_temperature", "degC"],
  ["LI-2101.PV", "Reflux drum level", "%", "", ""],
  ["DIST_MEOH", "", "wt%", "distillate_purity", "wt%"],
  ["FEED_MEOH", "", "wt%", "feed_composition", "wt%"],
];

function buildTags(mapped: number): Tag[] {
  return tagRows.map(([name, description, file_unit, meaning, unit], index) => {
    const trend = plant.spark(meaning).map((value) => (value !== null && file_unit === "kg/h" ? value * 1000 : value));
    const known = trend.filter((value) => value !== null);
    const isLab = !name.includes(".");
    const [labMinimum, labMaximum] = meaning === "distillate_purity" ? [99.5, 99.95] : [37.6, 42.5];
    const isMapped = index < mapped && meaning !== "";
    const reason = description ? `The description says "${description}".` : "The test name and unit match.";
    return {
      id: index + 1,
      name,
      description,
      file_unit,
      known_units: unit ? [unit] : [],
      source: isLab ? "lab" : "historian",
      count: isLab ? 736 : 52_992,
      first: dataStart,
      last: dataEnd,
      minimum: known.length ? Math.min(...known) : labMinimum,
      maximum: known.length ? Math.max(...known) : labMaximum,
      spark: trend,
      meaning: isMapped ? meaning : null,
      unit: isMapped ? unit : null,
      suggestion: meaning ? { meaning, unit, reason } : null,
    };
  });
}

const report = (tags: string[]): PlantFile["report"] => ({
  rows_read: 53_004, values_imported: 635_812, values_already_present: 0, conflicting_values: 0, duplicate_rows: 12, not_numeric: 38,
  rejected_times: 0, interval_seconds: 300, start: dataStart, end: dataEnd, tags,
  notes: ["Rows with units or descriptions under the header, not imported as data: 1."],
});

const file = (kind: PlantFile["kind"], name: string, over: Partial<PlantFile> = {}): PlantFile => ({
  id: randomUUID(), kind, name, size_bytes: 7_400_000,
  sha256: "9f2c4b7a6d1e8f3052c7b9a4d6e1f8032b5c7d9e1a3f4b6c8d0e2f4a6b8c0d2e",
  status: "imported", error: null, date_order: "auto", uploaded_at: "2026-12-20T08:12:00Z", uploaded_by: user.name,
  report: report([]), already_uploaded: false, ...over,
});

interface ColumnState {
  settings: ColumnInput & { id: string; site_id: string; site_name: string; data_note: string | null };
  files: PlantFile[];
  tags: Tag[];
  mappingVersion: number | null;
  events: PlantEvent[];
  rules: Rules;
  runs: Run[];
  reviews: Map<string, NonNullable<DeviationDetail["review"]>>;
  /** The events and the settings that each run used, by run id. */
  inputs: Map<string, { events: string; settings: string }>;
}

const inputsOf = ({ events, settings }: ColumnState) => {
  const { grades, initial_grade, lab_lag_minutes, steam_cost_per_t, currency } = settings;
  return {
    events: JSON.stringify(events),
    settings: JSON.stringify([grades, initial_grade, lab_lag_minutes, steam_cost_per_t, currency]),
  };
};

export class MockServer {
  loggedIn = false;
  private sites = [{ id: "s1", name: "Rheinwerk", location: "Germany" }];
  private columns = new Map<string, ColumnState>();

  constructor() {
    const base = {
      product: "Methanol recovery", timezone: "Europe/Berlin", initial_grade: "Standard", lab_lag_minutes: 20, steam_cost_per_t: 32,
      currency: "EUR", grades: [{ name: "Standard", min_purity: 99.5 }, { name: "High purity", min_purity: 99.85 }], site_id: "s1",
      site_name: "Rheinwerk",
    };
    const demo = this.addColumn({ ...base, id: "c1", name: "C-201", data_note: "Simulated data" });
    demo.tags = buildTags(tagRows.length);
    demo.mappingVersion = 1;
    demo.events = [...plant.events];
    const historianTags = demo.tags.filter((tag) => tag.source === "historian").map((tag) => tag.name);
    demo.files = [
      file("historian", "c201_historian_may_oct.csv", { report: report(historianTags) }),
      file("lab", "c201_lab.csv", { size_bytes: 61_000 }),
      file("events", "c201_events.csv", { size_bytes: 900 }),
      file("tag_list", "c201_tags.csv", { size_bytes: 1_200 }),
    ];
    demo.reviews = new Map(plant.cases.flatMap(({ deviation }) => (deviation.review ? [[deviation.id, deviation.review]] : [])));
    demo.runs = [this.finishedRun(demo, "full", "r2")];

    const partial = this.addColumn({
      ...base, id: "c2", name: "Mini-plant K1", product: "n-Butanol and water", data_note: "Mock data for interface work",
      steam_cost_per_t: null, currency: null,
    });
    partial.tags = buildTags(3);
    partial.files = [
      file("historian", "mini_plant_b006.csv", { size_bytes: 558_000 }),
      file("lab", "lab_results.csv", {
        size_bytes: 2_400, status: "failed", report: null,
        error:
          "Column sample_time: Dates such as 03/04/2026 can mean 3 April or 4 March. Choose the date order.",
      }),
    ];
  }

  private addColumn(settings: ColumnState["settings"]): ColumnState {
    const state: ColumnState = {
      settings, files: [], tags: [], mappingVersion: null, events: [], rules: firstRules(), runs: [], reviews: new Map(),
      inputs: new Map(),
    };
    this.columns.set(settings.id, state);
    return state;
  }

  private summary(state: ColumnState): RunSummary {
    const counted = Object.groupBy(plant.periods, (period) => period.status);
    const investigate = plant.cases.filter(({ deviation }) => deviation.level === "investigate");
    const excess = investigate.reduce((sum, { deviation }) => sum + deviation.excess_steam_t, 0);
    const { steam_cost_per_t: steamCost = null, currency = null } = state.settings;
    return {
      data_start: dataStart,
      data_end: dataEnd,
      operating_hours: 4314,
      usable_share: 0.74,
      time_shares: [
        { id: "normal", label: "Inside the expected range", hours: 2592, usable: true },
        { id: "high", label: "Higher than the expected range", hours: 504, usable: true },
        { id: "low", label: "Lower than the expected range", hours: 8, usable: true },
        { id: "off_spec", label: "Off-spec product, compared per tonne of feed", hours: 88, usable: true },
        { id: "few_comparables", label: "Too few comparable periods", hours: 488, usable: false },
        { id: "balance", label: "Material balance error", hours: 96, usable: false },
        { id: "bad_data", label: "Missing or bad data", hours: 18, usable: false },
        { id: "shutdown", label: "Shutdown", hours: 106, usable: false },
        { id: "unstable", label: "Not stable or still settling", hours: 520, usable: false },
      ],
      period_counts: Object.fromEntries(Object.entries(counted).map(([status, list]) => [status, list.length])),
      deviations: investigate.length,
      watch_items: plant.cases.length - investigate.length,
      off_spec_warnings: plant.cases.filter(({ deviation }) => deviation.kind === "off_spec_steam").length,
      excess_steam_t: excess,
      estimated_value: steamCost === null ? null : excess * steamCost,
      currency,
      range_coverage: 0.971,
      baseline_error_pct: 0.8,
      limits: [
        "The rules use starting values. No engineer has approved them.",
        "This data is simulated. It says nothing about a real plant.",
        "The first weeks have no result, because the app needs at least 8 comparable earlier periods.",
      ],
    };
  }

  private finishedRun(state: ColumnState, kind: Run["kind"], id: string): Run {
    const rules = state.rules.current;
    state.inputs.set(id, inputsOf(state));
    return {
      id,
      column_id: state.settings.id,
      kind,
      status: "done",
      error: null,
      created_at: "2026-12-21T10:02:00Z",
      finished_at: "2026-12-21T10:02:09Z",
      created_by: user.name,
      engine_version: "0.1.0",
      mapping_version: state.mappingVersion ?? 0,
      rules_version: rules.version,
      rules_approved: rules.approved_at !== null,
      files: state.files.map(({ id: fileId, name, sha256 }) => ({ id: fileId, name, sha256, deleted: false })),
      summary: this.summary(state),
    };
  }

  private setup(state: ColumnState): Setup {
    const mapped = new Set(state.tags.flatMap((tag) => (tag.meaning ? [tag.meaning] : [])));
    const missing = meta.meanings.filter((meaning) => meaning.required && !mapped.has(meaning.id)).map((meaning) => meaning.id);
    const filesWith = (...statuses: PlantFile["status"][]) =>
      state.files.filter(({ status }) => statuses.includes(status)).length;
    const pending = filesWith("queued", "importing", "deleting");
    const isConfirmed = state.mappingVersion !== null;
    return {
      files_imported: filesWith("imported"),
      files_pending: pending,
      files_failed: filesWith("failed"),
      tags_found: state.tags.length,
      tags_mapped: mapped.size,
      mapping_version: state.mappingVersion,
      missing_required: missing,
      events: state.events.length,
      can_analyze: missing.length === 0 && isConfirmed && pending === 0,
      can_check_quality: mapped.size > 0 && isConfirmed && pending === 0,
    };
  }

  private column(state: ColumnState): Column {
    const latest = state.runs.find((run) => run.kind === "full" && run.status === "done");
    const summary = latest?.summary;
    const hasData = state.tags.length > 0;
    const toReview = plant.cases.filter(({ deviation }) => deviation.level === "investigate" && !state.reviews.has(deviation.id));
    return {
      steam_cost_per_t: null,
      currency: null,
      ...state.settings,
      lab_lag_minutes: state.settings.lab_lag_minutes ?? 0,
      setup: this.setup(state),
      data_start: hasData ? dataStart : null,
      data_end: hasData ? dataEnd : null,
      latest_run_id: latest?.id ?? null,
      latest_run_at: latest?.finished_at ?? null,
      deviations: summary?.deviations ?? null,
      open_deviations: latest ? toReview.length : null,
      watch_items: summary?.watch_items ?? null,
      off_spec_warnings: summary?.off_spec_warnings ?? null,
      excess_steam_t: summary?.excess_steam_t ?? null,
      usable_share: summary?.usable_share ?? null,
      active_run_id: state.runs.find((run) => run.status === "queued" || run.status === "running")?.id ?? null,
    };
  }

  private stateOf(id: string | undefined): ColumnState {
    const state = this.columns.get(id ?? "");
    if (!state) throw new MockError(404, "This column does not exist, or you cannot open it.");
    return state;
  }

  private runOf(id: string | undefined): { state: ColumnState; run: Run } {
    for (const state of this.columns.values()) {
      const run = state.runs.find((candidate) => candidate.id === id);
      if (run) return { state, run };
    }
    throw new MockError(404, "This run does not exist.");
  }

  private deviation(id: string | undefined): DeviationDetail {
    const state = this.stateOf("c1");
    const index = plant.cases.findIndex(({ deviation }) => deviation.id === id);
    const found = plant.cases[index];
    const run = state.runs.find((candidate) => candidate.kind === "full" && candidate.status === "done");
    if (!found || !run) throw new MockError(404, "This deviation does not exist.");
    const { deviation, conditions } = found;
    const comparables = plant.periods.filter(
      ({ end, grade, basis, status }) =>
        end <= deviation.start && grade === deviation.grade && basis === "product" && status !== "high",
    );
    return {
      ...deviation,
      run_id: run.id,
      review: state.reviews.get(deviation.id) ?? null,
      run,
      column: this.column(state),
      conditions,
      periods: plant.periods.filter((period) => period.deviation_id === deviation.id),
      comparables: comparables.slice(-deviation.comparable_count),
      previous_id: plant.cases[index - 1]?.deviation.id ?? null,
      next_id: plant.cases[index + 1]?.deviation.id ?? null,
    };
  }

  private trends(id: string | undefined, padHours: number): Trends {
    const { start, end } = this.deviation(id);
    const from = Math.max(Date.parse(start) - padHours * HOUR, plant.dataStart);
    const to = Math.min(Date.parse(end) + padHours * HOUR, plant.dataEnd);
    const inside = (item: { start: string; end: string }) => Date.parse(item.end) > from && Date.parse(item.start) < to;
    const state = this.stateOf("c1");
    const tags = new Map(state.tags.flatMap((tag) => (tag.meaning ? [[tag.meaning, tag.name] as const] : [])));
    return {
      start: plant.iso(from),
      end: plant.iso(to),
      timezone: state.settings.timezone,
      series: plant.trendSeries(meta.meanings, tags, from, to),
      expected_steam: plant.expectedSteam(from, to),
      exclusions: plant.exclusions.filter(inside),
      issues: plant.issues.filter(inside),
      events: state.events.filter(inside),
    };
  }

  private listRuns(state: ColumnState): ListedRun[] {
    const present = inputsOf(state);
    return state.runs.map((run) => {
      const used = state.inputs.get(run.id) ?? present;
      return { ...run, events_changed: used.events !== present.events, settings_changed: used.settings !== present.settings };
    });
  }

  private startRun(state: ColumnState, kind: Run["kind"]): Run {
    const finished = this.finishedRun(state, kind, randomUUID());
    const queued: Run = { ...finished, status: "queued", finished_at: null, summary: null, created_at: now() };
    state.runs.unshift(queued);
    const replace = (next: Run) => state.runs.splice(state.runs.findIndex((run) => run.id === queued.id), 1, next);
    setTimeout(() => replace({ ...queued, status: "running" }), 1200);
    setTimeout(() => replace({ ...queued, status: "done", finished_at: now(), summary: this.summary(state) }), 4500);
    return queued;
  }

  private upload(state: ColumnState, body: Buffer): PlantFile {
    const text = body.toString("latin1");
    const name = /filename="([^"]+)"/.exec(text)?.[1] ?? "file";
    const kinds = ["historian", "lab", "events", "tag_list"] as const;
    const kind = kinds.find((candidate) => text.includes(`\r\n\r\n${candidate}\r\n`)) ?? "historian";
    const existing = state.files.find((entry) => entry.name === name && entry.status === "imported");
    if (existing) return { ...existing, already_uploaded: true };
    const added = file(kind, name, { status: "queued", report: null, uploaded_at: now(), size_bytes: body.length });
    state.files.unshift(added);
    setTimeout(() => (added.status = "importing"), 1000);
    setTimeout(() => {
      added.status = "imported";
      added.report = report(["FI-2101.PV", "FI-2105.PV"]);
      if (state.tags.length === 0) state.tags = buildTags(0);
    }, 3500);
    return added;
  }

  private deleteFile(id: string | undefined): PlantFile {
    const state = [...this.columns.values()].find((candidate) => candidate.files.some((entry) => entry.id === id));
    const found = state?.files.find((entry) => entry.id === id);
    if (!state || !found) throw new MockError(404, "This file does not exist.");
    found.status = "deleting";
    found.error = null;
    setTimeout(() => {
      state.files = state.files.filter((entry) => entry !== found);
      for (const used of state.runs.flatMap((run) => run.files)) used.deleted ||= used.id === id;
    }, 1500);
    return found;
  }

  /** The answer as the real API gives it: a status, and JSON unless the body is empty. */
  respond(method: string, url: URL, body: Buffer): { status: number; json: string | null } {
    try {
      const answer = this.handle(method, url, body);
      return answer === undefined ? { status: 204, json: null } : { status: 200, json: JSON.stringify(answer) };
    } catch (error) {
      if (!(error instanceof MockError)) throw error;
      return { status: error.status, json: JSON.stringify({ code: "mock", message: error.message, details: [] }) };
    }
  }

  private handle(method: string, { pathname: path, searchParams }: URL, body: Buffer): unknown {
    const [, , area, id, action] = path.split("/");
    if (path === "/api/meta") return meta;
    if (path === "/api/auth/login") {
      if (parse<LoginInput>(body).password !== "demo") throw new MockError(401, "The email or the password is not correct.");
      this.loggedIn = true;
      return user;
    }
    if (path === "/api/auth/logout") {
      this.loggedIn = false;
      return undefined;
    }
    if (!this.loggedIn) throw new MockError(401, "Log in to continue.");
    if (path === "/api/auth/me") return user;

    switch (area) {
      case "sites": return this.siteRoute(method, id, action, body);
      case "columns": return this.columnRoute(method, this.stateOf(id), action, body);
      case "files": return action === "original" ? "sample_time,test,value" : this.deleteFile(id);
      case "events": return this.eventRoute(method, id, body);
      case "rules": return this.approve(id);
      case "runs": return this.runRoute(id, action);
      case "deviations":
        if (action === "trends") return this.trends(id, Number(searchParams.get("pad_hours")));
        if (action === "review") return this.review(id, parse(body));
        return this.deviation(id);
      default: throw new MockError(404, "The mock has no answer for this address.");
    }
  }

  private siteRoute(method: string, id: string | undefined, action: string | undefined, body: Buffer): unknown {
    const siteWithColumns = (site: MockServer["sites"][number]) => {
      const states = [...this.columns.values()].filter((state) => state.settings.site_id === site.id);
      return { ...site, columns: states.map((state) => this.column(state)) };
    };
    if (action === "columns" && id) {
      const site = this.sites.find((candidate) => candidate.id === id);
      if (!site) throw new MockError(404, "This site does not exist.");
      const settings = { ...parse<ColumnInput>(body), id: randomUUID(), site_id: id, site_name: site.name, data_note: null };
      return this.column(this.addColumn(settings));
    }
    if (method === "DELETE" && id) {
      const index = this.sites.findIndex((candidate) => candidate.id === id);
      if (index === -1) throw new MockError(404, "This site does not exist.");
      this.sites.splice(index, 1);
      for (const [columnId, state] of this.columns) {
        if (state.settings.site_id === id) this.columns.delete(columnId);
      }
      return undefined;
    }
    if (method === "POST") {
      const site = { ...parse<SiteInput>(body), id: randomUUID() };
      this.sites.push(site);
      return siteWithColumns(site);
    }
    return this.sites.map(siteWithColumns);
  }

  private columnRoute(method: string, state: ColumnState, action: string | undefined, body: Buffer): unknown {
    const tagList = () => ({
      tags: state.tags,
      mapping_version: state.mappingVersion,
      confirmed_at: state.mappingVersion ? "2026-12-20T08:20:00Z" : null,
      confirmed_by: state.mappingVersion ? user.name : null,
    });
    switch (action) {
      case "files": return method === "POST" ? this.upload(state, body) : state.files;
      case "tags": return tagList();
      case "mapping": {
        const { items: wanted, base_version = null } = parse<MappingInput>(body);
        if (base_version !== state.mappingVersion) {
          throw new MockError(409, "Someone changed the tags after you opened this page. Reload and try again.");
        }
        const items = new Map(wanted.map((item) => [item.tag_id, item]));
        state.tags = state.tags.map((tag) => {
          const { meaning = null, unit = null } = items.get(tag.id) ?? {};
          return { ...tag, meaning, unit };
        });
        state.mappingVersion = (state.mappingVersion ?? 0) + 1;
        return tagList();
      }
      case "events": {
        if (method === "GET") return state.events;
        const added = this.toEvent(randomUUID(), parse(body));
        state.events.push(added);
        return added;
      }
      case "rules": {
        if (method === "POST") {
          const { values, note = "" } = parse<RuleSetInput>(body);
          const version = state.rules.current.version + 1;
          const current = {
            id: `rules-${version}`, version, values, note, created_at: now(), created_by: user.name,
            approved_at: null, approved_by: null,
          };
          state.rules = { ...state.rules, current, history: [current, ...state.rules.history] };
        }
        return state.rules;
      }
      case "runs": return method === "POST" ? this.startRun(state, parse<{ kind: Run["kind"] }>(body).kind) : this.listRuns(state);
      default:
        if (method === "DELETE") {
          this.columns.delete(state.settings.id);
          return undefined;
        }
        if (method === "PATCH") state.settings = { ...state.settings, ...parse<Partial<ColumnInput>>(body) };
        return this.column(state);
    }
  }

  private toEvent(id: string, input: EventInput): PlantEvent {
    if (input.end_local <= input.start_local) throw new MockError(422, "The end must be later than the start.");
    // Only right in summer time, which covers most of the mock data.
    const utc = (local: string) => new Date(`${local}:00+02:00`).toISOString();
    return {
      id,
      type: input.type,
      start: utc(input.start_local),
      end: utc(input.end_local),
      grade: input.grade ?? null,
      description: input.description ?? "",
      source: "manual",
    };
  }

  private eventRoute(method: string, id: string | undefined, body: Buffer): unknown {
    const state = [...this.columns.values()].find((candidate) => candidate.events.some((event) => event.id === id));
    if (!state || !id) throw new MockError(404, "This event does not exist.");
    if (method === "DELETE") {
      state.events = state.events.filter((event) => event.id !== id);
      return undefined;
    }
    const changed = this.toEvent(id, parse(body));
    state.events = state.events.map((event) => (event.id === id ? changed : event));
    return changed;
  }

  private approve(id: string | undefined): unknown {
    const state = [...this.columns.values()].find((candidate) => candidate.rules.current.id === id);
    if (!state) throw new MockError(404, "These rules do not exist.");
    const current = { ...state.rules.current, approved_at: now(), approved_by: user.name };
    state.rules = { ...state.rules, current, history: [current, ...state.rules.history.slice(1)] };
    return state.rules;
  }

  private runRoute(id: string | undefined, action: string | undefined): unknown {
    const { state, run } = this.runOf(id);
    if (action === "periods") return { run_id: run.id, periods: plant.periods };
    if (action === "deviations") {
      return plant.cases.map(({ deviation }) => ({
        ...deviation, run_id: run.id, review: state.reviews.get(deviation.id) ?? null,
      }));
    }
    const health = state.tags.flatMap((tag) => {
      const meaning = meta.meanings.find((candidate) => candidate.id === tag.meaning);
      if (!meaning || tag.source === "lab") return [];
      const isStuck = meaning.id === "condensate_temperature";
      return [{
        tag: tag.name,
        meaning: meaning.id,
        label: meaning.label,
        unit: meaning.unit,
        good_share: isStuck ? 0.9962 : 0.9984,
        gap_hours: 7,
        stuck_hours: isStuck ? 10 : 0,
        impossible_count: meaning.id === "steam_flow" ? 3 : 0,
      }];
    });
    return {
      run, tags: health, issues: plant.issues, balance: plant.balance, balance_limit_pct: 3, exclusions: plant.exclusions,
    } satisfies Quality;
  }

  private review(id: string | undefined, input: ReviewInput): unknown {
    const { deviation } = plant.cases.find((candidate) => candidate.deviation.id === id) ?? {};
    if (!deviation) throw new MockError(404, "This deviation does not exist.");
    const review = { minutes_spent: null, ...input, reviewed_by: user.name, reviewed_at: now(), carried_over: false };
    this.stateOf("c1").reviews.set(deviation.id, review);
    return { ...deviation, review };
  }
}
