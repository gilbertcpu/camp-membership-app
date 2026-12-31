import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useContext, useEffect, useState } from "react";
import {
  ApiError,
  type AppConfig,
  api,
  type Branch,
  type BranchInfo,
  type BranchPackage,
  type Profile,
  type User,
} from "./api";

/** Pengguna yang sedang masuk; null kalau belum masuk. */
export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: () =>
      api<User>("/auth/me").catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }),
    staleTime: 60_000,
  });
}

/** Untuk halaman yang hanya terbuka setelah masuk. */
export function useUser(): User {
  const { data } = useMe();
  if (!data) throw new Error("useUser dipakai di halaman yang belum masuk");
  return data;
}

export function useConfig() {
  return useQuery({
    queryKey: ["config"],
    queryFn: () => api<AppConfig>("/config"),
    staleTime: Number.POSITIVE_INFINITY,
  }).data;
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api<void>("/auth/logout", { method: "POST" }),
    onSuccess: () => {
      queryClient.clear();
      window.location.assign("/welcome");
    },
  });
}

export function useProfile() {
  return useQuery({ queryKey: ["profile"], queryFn: () => api<Profile>("/me/profile") });
}

export function usePackages(branchId: number) {
  return useQuery({
    queryKey: ["packages", branchId],
    queryFn: () => api<BranchPackage[]>(`/branches/${branchId}/packages`),
    staleTime: 60_000,
  });
}

/** Hitung mundur dari sisa detik yang dihitung server. */
export function useCountdown(seconds: number, startedAt: number): number {
  const deadline = startedAt + seconds * 1000;
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(timer);
  }, []);
  return Math.max(0, Math.ceil((deadline - now) / 1000));
}

interface BranchState {
  branches: BranchInfo[];
  branch: BranchInfo;
  choose: (id: number) => void;
}
const BranchContext = createContext<BranchState | null>(null);
const STORAGE_KEY = "camp-cabang";

export function remember(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Penyimpanan diblokir: pilihan tetap berlaku sampai halaman ditutup.
  }
}
export function recall(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

/** Cabang yang dipilih berlaku di semua halaman dan diingat di perangkat ini. */
export function BranchProvider({ children }: { children: ReactNode }) {
  const [selected, setSelected] = useState(() => Number(recall(STORAGE_KEY)) || null);
  const { data, error, refetch } = useQuery({
    queryKey: ["branches"],
    queryFn: () => api<BranchInfo[]>("/branches"),
    staleTime: Number.POSITIVE_INFINITY,
  });
  const branch = data?.find((b) => b.id === selected) ?? data?.[0];
  if (error)
    return (
      <main className="mx-auto flex min-h-dvh max-w-[430px] flex-col gap-5 px-6 pt-24 pb-7">
        <h1 className="title-lg">Can’t open the app.</h1>
        <p className="text-[17px] text-soft leading-normal">{error.message}</p>
        <button type="button" className="pill pill-ink mt-auto" onClick={() => refetch()}>
          Try again
        </button>
      </main>
    );
  if (!data || !branch) return null;

  const choose = (id: number) => {
    setSelected(id);
    remember(STORAGE_KEY, String(id));
  };
  return (
    <BranchContext.Provider value={{ branches: data, branch, choose }}>
      {children}
    </BranchContext.Provider>
  );
}

export function useBranch(): BranchState {
  const value = useContext(BranchContext);
  if (!value) throw new Error("useBranch harus dipakai di dalam BranchProvider");
  return value;
}

/** Cabang yang sedang dijaga admin. Owner boleh berganti cabang. */
export function useStaffBranch(): {
  branch: Branch;
  others: Branch[];
  choose: (id: number) => void;
} {
  const user = useUser();
  const { branches, branch, choose } = useBranch();
  if (user.role === "owner")
    return { branch, others: branches.filter((b) => b.id !== branch.id), choose };
  const own = branches.find((b) => b.id === user.admin_branch_id) ?? branch;
  return { branch: own, others: [], choose };
}
