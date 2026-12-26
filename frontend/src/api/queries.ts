import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, send } from "./client";
import type {
  ColumnInput, DateOrder, EventInput, FileKind, LoginInput, MappingInput, PlantFile, ReviewInput, RuleSetInput, Run, RunKind,
  SiteInput, Trends, User,
} from "./types";

export const keys = {
  meta: ["meta"],
  me: ["me"],
  sites: ["sites"],
  column: (id: string) => ["column", id],
  files: (columnId: string) => ["column", columnId, "files"],
  tags: (columnId: string) => ["column", columnId, "tags"],
  events: (columnId: string) => ["column", columnId, "events"],
  rules: (columnId: string) => ["column", columnId, "rules"],
  runs: (columnId: string) => ["column", columnId, "runs"],
  quality: (runId: string) => ["run", runId, "quality"],
  periods: (runId: string) => ["run", runId, "periods"],
  deviations: (runId: string) => ["run", runId, "deviations"],
  deviation: (id: string) => ["deviation", id],
  trends: (deviationId: string, padHours: number) => ["trends", deviationId, padHours],
};

const POLL_MS = 1500;
/** For an answer that a layout requests early: a part of the screen that opens a moment later does not ask again. */
const REUSE_MS = 5000;
export const isActive = (run: Run) => run.status === "queued" || run.status === "running";
export const isBusy = ({ status, error }: PlantFile) =>
  status === "queued" || status === "importing" || (status === "deleting" && !error);

export const useMeta = () =>
  useQuery({ queryKey: keys.meta, queryFn: () => send(api.GET("/api/meta")), staleTime: Infinity });

/** The current user, or null when nobody is logged in. */
export const useMe = () =>
  useQuery({
    queryKey: keys.me,
    staleTime: Infinity,
    queryFn: async (): Promise<User | null> => {
      try {
        return await send(api.GET("/api/auth/me"));
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
  });

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: LoginInput) => send(api.POST("/api/auth/login", { body })),
    onSuccess: (user) => {
      client.setQueryData(keys.me, user);
      // After an ended session, the page is still open and some of its content could not load.
      return client.invalidateQueries({ predicate: ({ state }) => state.status === "error" });
    },
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => send(api.POST("/api/auth/logout")),
    onSuccess: () => {
      client.clear();
      client.setQueryData(keys.me, null);
    },
  });
}

export const useSites = () => useQuery({ queryKey: keys.sites, queryFn: () => send(api.GET("/api/sites")) });

export function useCreateSite() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: SiteInput) => send(api.POST("/api/sites", { body })),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.sites }),
  });
}

export function useDeleteSite() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (siteId: string) => send(api.DELETE("/api/sites/{site_id}", { params: { path: { site_id: siteId } } })),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.sites }),
  });
}

export function useCreateColumn(siteId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: ColumnInput) =>
      send(api.POST("/api/sites/{site_id}/columns", { params: { path: { site_id: siteId } }, body })),
    onSuccess: (column) => {
      client.setQueryData(keys.column(column.id), column);
      return client.invalidateQueries({ queryKey: keys.sites });
    },
  });
}

export function useDeleteColumn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (columnId: string) =>
      send(api.DELETE("/api/columns/{column_id}", { params: { path: { column_id: columnId } } })),
    onSuccess: (_, columnId) => {
      client.removeQueries({ queryKey: keys.column(columnId) });
      return client.invalidateQueries({ queryKey: keys.sites });
    },
  });
}

export const useColumn = (id: string) =>
  useQuery({
    queryKey: keys.column(id),
    queryFn: () => send(api.GET("/api/columns/{column_id}", { params: { path: { column_id: id } } })),
    refetchInterval: ({ state }) =>
      state.data && (state.data.active_run_id || state.data.setup.files_pending > 0) ? POLL_MS : false,
  });

function useReloadColumn(columnId: string) {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: keys.column(columnId) }),
      client.invalidateQueries({ queryKey: keys.sites }),
    ]);
}

/** Runs a change on one column, then reloads everything the column shows. */
function useColumnChange<Input, Output>(columnId: string, change: (input: Input) => Promise<Output>) {
  return useMutation({ mutationFn: change, onSettled: useReloadColumn(columnId) });
}

export const useUpdateColumn = (columnId: string) =>
  useColumnChange(columnId, ({ timezone: _fixed, ...body }: ColumnInput) =>
    send(api.PATCH("/api/columns/{column_id}", { params: { path: { column_id: columnId } }, body })),
  );

export const useFiles = (columnId: string) =>
  useQuery({
    queryKey: keys.files(columnId),
    queryFn: () => send(api.GET("/api/columns/{column_id}/files", { params: { path: { column_id: columnId } } })),
    refetchInterval: ({ state }) => (state.data?.some(isBusy) ? POLL_MS : false),
  });

export interface NewFile {
  content: File;
  kind: FileKind;
}

function uploadFile(columnId: string, { content, kind }: NewFile, dateOrder: DateOrder): Promise<PlantFile> {
  const form = new FormData();
  form.set("kind", kind);
  form.set("date_order", dateOrder);
  form.set("file", content);
  return send(
    api.POST("/api/columns/{column_id}/files", {
      params: { path: { column_id: columnId } },
      body: { kind, date_order: dateOrder, file: content.name },
      bodySerializer: () => form,
    }),
  );
}

const deleteFile = (fileId: string) => send(api.DELETE("/api/files/{file_id}", { params: { path: { file_id: fileId } } }));

export const useUpload = (columnId: string) =>
  useColumnChange(columnId, async ({ files, dateOrder }: { files: NewFile[]; dateOrder: DateOrder }) => {
    const uploaded: PlantFile[] = [];
    for (const [index, file] of files.entries()) {
      try {
        uploaded.push(await uploadFile(columnId, file, dateOrder));
      } catch (cause) {
        if (!(cause instanceof ApiError)) throw cause;
        const left = files.slice(index).map(({ content }) => content.name);
        throw new ApiError(cause.status, cause.message, [...cause.details, `Not uploaded: ${left.join(", ")}`], { cause });
      }
    }
    return uploaded;
  });

interface Replacement {
  failed: PlantFile;
  /** Without it, the app reads the failed file again. */
  corrected?: File;
  dateOrder: DateOrder;
}

/** Uploads a failed file again and removes the failed one. */
export const useReplaceFile = (columnId: string) =>
  useColumnChange(columnId, async ({ failed, corrected, dateOrder }: Replacement) => {
    const original = () =>
      send(api.GET("/api/files/{file_id}/original", { params: { path: { file_id: failed.id } }, parseAs: "blob" }));
    const content = corrected ?? new File([await original()], failed.name);
    await uploadFile(columnId, { content, kind: failed.kind }, dateOrder);
    await deleteFile(failed.id);
  });

export const useDeleteFile = (columnId: string) => useColumnChange(columnId, deleteFile);

export const useTags = (columnId: string) =>
  useQuery({
    queryKey: keys.tags(columnId),
    staleTime: REUSE_MS,
    queryFn: () => send(api.GET("/api/columns/{column_id}/tags", { params: { path: { column_id: columnId } } })),
    // A newer mapping replaces the choices on the screen, so it must not arrive while the user is editing.
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });

/** A refused mapping does not reload the tags, because that would drop the choices that are not saved. */
export const useSaveMapping = (columnId: string) =>
  useMutation({
    mutationFn: (body: MappingInput) =>
      send(api.PUT("/api/columns/{column_id}/mapping", { params: { path: { column_id: columnId } }, body })),
    onSuccess: useReloadColumn(columnId),
  });

export const useEvents = (columnId: string) =>
  useQuery({
    queryKey: keys.events(columnId),
    queryFn: () => send(api.GET("/api/columns/{column_id}/events", { params: { path: { column_id: columnId } } })),
  });

/** Adds an event, or changes the event with the given id. */
export const useSaveEvent = (columnId: string, eventId: string | null) =>
  useColumnChange(columnId, (body: EventInput) =>
    eventId
      ? send(api.PUT("/api/events/{event_id}", { params: { path: { event_id: eventId } }, body }))
      : send(api.POST("/api/columns/{column_id}/events", { params: { path: { column_id: columnId } }, body })),
  );

export const useDeleteEvent = (columnId: string) =>
  useColumnChange(columnId, (eventId: string) =>
    send(api.DELETE("/api/events/{event_id}", { params: { path: { event_id: eventId } } })),
  );

export const useRules = (columnId: string) =>
  useQuery({
    queryKey: keys.rules(columnId),
    queryFn: () => send(api.GET("/api/columns/{column_id}/rules", { params: { path: { column_id: columnId } } })),
  });

export const useSaveRules = (columnId: string) =>
  useColumnChange(columnId, (body: RuleSetInput) =>
    send(api.POST("/api/columns/{column_id}/rules", { params: { path: { column_id: columnId } }, body })),
  );

export const useApproveRules = (columnId: string) =>
  useColumnChange(columnId, (ruleSetId: string) =>
    send(api.POST("/api/rules/{rule_set_id}/approve", { params: { path: { rule_set_id: ruleSetId } } })),
  );

/** All runs of a column, newest first. */
export const useRuns = (columnId: string) =>
  useQuery({
    queryKey: keys.runs(columnId),
    staleTime: REUSE_MS,
    queryFn: () => send(api.GET("/api/columns/{column_id}/runs", { params: { path: { column_id: columnId } } })),
    refetchInterval: ({ state }) => (state.data?.some(isActive) ? POLL_MS : false),
  });

export const useStartRun = (columnId: string) =>
  useColumnChange(columnId, (kind: RunKind) =>
    send(api.POST("/api/columns/{column_id}/runs", { params: { path: { column_id: columnId } }, body: { kind } })),
  );

export const useQuality = (runId: string) =>
  useQuery({
    queryKey: keys.quality(runId),
    queryFn: () => send(api.GET("/api/runs/{run_id}/quality", { params: { path: { run_id: runId } } })),
  });

export const usePeriods = (runId: string) =>
  useQuery({
    queryKey: keys.periods(runId),
    queryFn: () => send(api.GET("/api/runs/{run_id}/periods", { params: { path: { run_id: runId } } })),
  });

export const useDeviations = (runId: string) =>
  useQuery({
    queryKey: keys.deviations(runId),
    queryFn: () => send(api.GET("/api/runs/{run_id}/deviations", { params: { path: { run_id: runId } } })),
  });

export const useDeviation = (id: string) =>
  useQuery({
    queryKey: keys.deviation(id),
    queryFn: () => send(api.GET("/api/deviations/{deviation_id}", { params: { path: { deviation_id: id } } })),
  });

// openapi-fetch types a [time, value] pair as a plain array, so this check restores the pair.
const isPoint = (pair: (number | null)[]): pair is [number, number | null] => typeof pair[0] === "number";

export const useTrends = (deviationId: string, padHours: number) =>
  useQuery({
    queryKey: keys.trends(deviationId, padHours),
    staleTime: REUSE_MS,
    queryFn: async (): Promise<Trends> => {
      const trends = await send(
        api.GET("/api/deviations/{deviation_id}/trends", {
          params: { path: { deviation_id: deviationId }, query: { pad_hours: padHours } },
        }),
      );
      return { ...trends, series: trends.series.map((series) => ({ ...series, points: series.points.filter(isPoint) })) };
    },
    placeholderData: (previous) => previous,
  });

export function useSaveReview(deviationId: string, runId: string, columnId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: ReviewInput) =>
      send(api.PUT("/api/deviations/{deviation_id}/review", { params: { path: { deviation_id: deviationId } }, body })),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: keys.deviation(deviationId) }),
        client.invalidateQueries({ queryKey: keys.deviations(runId) }),
        client.invalidateQueries({ queryKey: keys.column(columnId) }),
        client.invalidateQueries({ queryKey: keys.sites }),
      ]),
  });
}
