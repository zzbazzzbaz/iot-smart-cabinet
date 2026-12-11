export interface HealthStatus {
  status: "ok" | "error";
  database: "connected" | "disconnected";
  device_id: string;
}

export interface CabinetSlot {
  slot_no: number;
  device_id: string;
  is_open: boolean;
  pressure_raw: number;
  pressure_grams: number;
  is_occupied: boolean;
  updated_at: string;
}

export interface TelemetryPoint {
  id: number;
  slot_no: number;
  is_open: boolean;
  pressure_raw: number;
  pressure_grams: number;
  recorded_at: string;
}

export type CommandAction = "open" | "close";

export type CommandStatus = "sent" | "device_offline" | "failed";

export interface CommandLog {
  cmd_id: string;
  device_id: string;
  slot_no: number;
  action: CommandAction;
  source: string;
  status: CommandStatus;
  created_at: string;
}

export interface DashboardNotice {
  type: "info" | "warning" | "error";
  message: string;
}
