export type Team = { id: string; name: string; role: "owner" | "admin" | "developer" | "viewer" };
export type Profile = { id: string; display_name: string; email: string; demo: boolean; preferences: { theme: "dark" | "light"; notifications: boolean } };
export type Project = {
  id: string; name: string; description: string; repository_url: string; framework: string;
  branch: string; build_command: string; start_command: string; environment: string; created_at: string; activity?: Activity[];
};
export type Deployment = {
  id: string; name: string; project_id: string; environment: string; status: string; source: string;
  revision: string; url: string; duration_seconds: string; created_at: string;
};
export type Activity = { id: string; action: string; resource: string; created_at: string };
export type DataRow = { id: string; name: string; created_at: string; data: Record<string, string | number | string[]> };
export type Overview = {
  projects: number; status: Record<string, number>; recent: Deployment[]; activity: Activity[];
  metrics: DataRow[]; frequency: { name: string; count: number }[]; demo: boolean;
};
export type Notice = { id: string; message: string; severity: string; read: boolean; created_at: string };
export type Integration = { github: boolean; render: boolean; agent: boolean; prometheus: boolean; openai: boolean };
