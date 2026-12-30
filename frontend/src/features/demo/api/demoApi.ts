import { apiRequest } from "@/lib/apiClient";

export interface DemoAccountInfo {
  role_label: string;
  email: string;
  password: string;
  full_name: string;
  redirect: string;
}

export interface DemoInfoResponse {
  demo_mode: boolean;
  notice: string | null;
  accounts: DemoAccountInfo[];
  owner_accounts?: DemoAccountInfo[];
  sample_qr_paths: Array<{ table: string; path: string }>;
}

let cachedPromise: Promise<DemoInfoResponse> | null = null;

export function fetchDemoInfo(): Promise<DemoInfoResponse> {
  if (!cachedPromise) {
    cachedPromise = apiRequest<DemoInfoResponse>("/demo/info", { skipAuth: true }).catch(() => ({
      demo_mode: false,
      notice: null,
      accounts: [],
      owner_accounts: [],
      sample_qr_paths: [],
    }));
  }
  return cachedPromise;
}
