import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type FindingParams, type ReviewListParams } from "./client";
import type { Decision, Language, Triage } from "./types";

export const qk = {
  config: ["config"] as const,
  aiSettings: ["settings", "ai"] as const,
  stats: ["stats"] as const,
  rules: ["rules"] as const,
  samples: ["samples"] as const,
  reviews: (p: ReviewListParams) => ["reviews", p] as const,
  review: (id: string) => ["review", id] as const,
  file: (rid: string, fid: string) => ["review", rid, "file", fid] as const,
  findings: (rid: string, p: FindingParams) => ["review", rid, "findings", p] as const,
  graph: (rid: string) => ["review", rid, "graph"] as const,
  explanation: (rid: string, lang: Language) => ["review", rid, "explanation", lang] as const,
};

export const useConfig = () => useQuery({ queryKey: qk.config, queryFn: api.config, staleTime: 5 * 60_000 });
export const useAiSettings = () => useQuery({ queryKey: qk.aiSettings, queryFn: api.aiSettings });
export function useSaveAiSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.saveAiSettings,
    onSuccess: (data) => {
      qc.setQueryData(qk.aiSettings, data);
      void qc.invalidateQueries({ queryKey: qk.config });
    },
  });
}
export const useTestAi = () => useMutation({ mutationFn: api.testAi });
export const useStats = () => useQuery({ queryKey: qk.stats, queryFn: api.stats, staleTime: 15_000 });
export const useRules = () => useQuery({ queryKey: qk.rules, queryFn: api.rules, staleTime: Infinity });
export const useSamples = () => useQuery({ queryKey: qk.samples, queryFn: api.samples, staleTime: Infinity });

export const useReviews = (p: ReviewListParams) =>
  useQuery({ queryKey: qk.reviews(p), queryFn: () => api.listReviews(p), placeholderData: keepPreviousData });

/** Paged review list ("Load more"): pages are fetched by offset. */
export const useInfiniteReviews = (p: Omit<ReviewListParams, "offset" | "limit">, pageSize = 20) =>
  useInfiniteQuery({
    queryKey: ["reviews", "infinite", p, pageSize],
    queryFn: ({ pageParam }) => api.listReviews({ ...p, limit: pageSize, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.items.length < last.total ? last.offset + last.limit : undefined),
    placeholderData: keepPreviousData,
  });

export const useReview = (id: string | undefined) =>
  useQuery({ queryKey: qk.review(id ?? ""), queryFn: () => api.getReview(id!), enabled: !!id, staleTime: 30_000 });

export const useFile = (rid: string | undefined, fid: string | undefined) =>
  useQuery({
    queryKey: qk.file(rid ?? "", fid ?? ""),
    queryFn: () => api.getFile(rid!, fid!),
    enabled: !!rid && !!fid,
    staleTime: Infinity,
  });

export const useFindings = (rid: string | undefined, p: FindingParams) =>
  useQuery({
    queryKey: qk.findings(rid ?? "", p),
    queryFn: () => api.listFindings(rid!, p),
    enabled: !!rid,
    placeholderData: keepPreviousData,
  });

export const useGraph = (rid: string | undefined) =>
  useQuery({ queryKey: qk.graph(rid ?? ""), queryFn: () => api.getGraph(rid!), enabled: !!rid, staleTime: Infinity });

/** Cached explanation for a language (``null`` while none exists). */
export const useExplanation = (rid: string | undefined, lang: Language) =>
  useQuery({ queryKey: qk.explanation(rid ?? "", lang), queryFn: () => api.getExplanation(rid!, lang), enabled: !!rid, staleTime: Infinity });

export function useGenerateExplanation(rid: string, lang: Language) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (regenerate: boolean = false) => api.createExplanation(rid, lang, regenerate),
    onSuccess: (data) => qc.setQueryData(qk.explanation(rid, lang), data),
  });
}

export function useCreateReview() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.createReview,
    onSuccess: (data) => {
      qc.setQueryData(qk.review(data.id), data);
      void qc.invalidateQueries({ queryKey: ["reviews"] });
      void qc.invalidateQueries({ queryKey: qk.stats });
    },
  });
}

export function useGitReview() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.gitReview,
    onSuccess: (data) => {
      qc.setQueryData(qk.review(data.id), data);
      void qc.invalidateQueries({ queryKey: ["reviews"] });
      void qc.invalidateQueries({ queryKey: qk.stats });
    },
  });
}

export function useRerun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: api.gitRerun,
    onSuccess: (data) => {
      qc.setQueryData(qk.review(data.id), data);
      void qc.invalidateQueries({ queryKey: ["reviews"] });
      void qc.invalidateQueries({ queryKey: qk.stats });
    },
  });
}

export function usePatchReview(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { title?: string; description?: string | null; decision?: Decision; decision_note?: string | null }) =>
      api.patchReview(id, body),
    onSuccess: (data) => {
      qc.setQueryData(qk.review(id), data);
      void qc.invalidateQueries({ queryKey: ["reviews"] });
      void qc.invalidateQueries({ queryKey: qk.stats });
    },
  });
}

export function useDeleteReview() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.deleteReview(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["reviews"] });
      void qc.invalidateQueries({ queryKey: qk.stats });
    },
  });
}

export function usePatchFinding(rid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, triage, note }: { id: string; triage?: Triage; note?: string | null }) =>
      api.patchFinding(rid, id, { triage, triage_note: note }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["review", rid, "findings"] }),
  });
}
