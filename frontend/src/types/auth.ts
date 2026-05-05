export type UserRole = "ADMIN" | "EXPERT" | "AI_POWERED_EXPERT";

export interface User {
  id: string;
  email: string;
  fullName: string;
  role: UserRole;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  accessToken: string;
  tokenType: "bearer";
  user: User;
}

export interface AuthSession {
  accessToken: string;
  user: User;
}
