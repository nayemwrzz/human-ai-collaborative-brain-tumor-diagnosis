import { FormEvent, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";

import { login } from "../api/authApi";
import { Button } from "../components/ui/Button";
import { getAuthSession, setAuthSession } from "../stores/authStore";
import { getRoleLandingPath } from "../utils/routing";

export function LoginPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("expert@example.com");
  const [password, setPassword] = useState("password123");
  const session = getAuthSession();

  const loginMutation = useMutation({
    mutationFn: login,
    onSuccess: (response) => {
      setAuthSession({ accessToken: response.accessToken, user: response.user });
      navigate(getRoleLandingPath(response.user.role), { replace: true });
    },
  });

  if (session) {
    return <Navigate to={getRoleLandingPath(session.user.role)} replace />;
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    loginMutation.mutate({ email: email.trim(), password });
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#eef3f8] px-4">
      <div className="w-full max-w-md rounded-lg border border-clinical-line bg-white p-8 shadow-sm">
        <div className="mb-8">
          <p className="text-sm font-semibold uppercase tracking-wide text-clinical-teal">MRI Helper</p>
          <h1 className="mt-2 text-2xl font-semibold text-clinical-ink">Expert login</h1>
          <p className="mt-2 text-sm text-clinical-muted">Use mock credentials for the first research milestone.</p>
        </div>

        <form className="space-y-5" onSubmit={handleSubmit}>
          <label className="block text-sm font-semibold text-clinical-ink">
            Email
            <input
              className="mt-2 h-11 w-full rounded-md border border-clinical-line px-3 outline-none focus:border-clinical-blue focus:ring-2 focus:ring-blue-100"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
            />
          </label>
          <label className="block text-sm font-semibold text-clinical-ink">
            Password
            <input
              className="mt-2 h-11 w-full rounded-md border border-clinical-line px-3 outline-none focus:border-clinical-blue focus:ring-2 focus:ring-blue-100"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
          </label>
          {loginMutation.isError && (
            <p className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              Login failed. Try expert@example.com with password password123.
            </p>
          )}
          <Button className="w-full" type="submit" disabled={loginMutation.isPending}>
            {loginMutation.isPending ? "Signing in..." : "Sign in"}
          </Button>
        </form>
      </div>
    </main>
  );
}
