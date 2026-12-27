
"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Flame, ArrowRight, ChefHat, ShieldCheck, Sparkles } from "lucide-react";
import { api, setStoredToken } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [signupSuccess, setSignupSuccess] = useState(false);

  useEffect(() => {
    setSignupSuccess(
      new URLSearchParams(window.location.search).get("registered") === "1"
    );
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);

    try {
      const res = await api.login(email.trim(), password);
      setStoredToken(res.token);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="min-h-screen bg-[#fffaf3] flex items-center justify-center p-4 sm:p-8">
      <div className="w-full max-w-6xl min-h-[650px] grid lg:grid-cols-2 bg-white rounded-[32px] overflow-hidden shadow-2xl shadow-orange-900/10 border border-orange-100">

        {/* Left food image section */}
        <section className="relative hidden lg:block overflow-hidden">
          <img
            src="https://images.unsplash.com/photo-1546069901-ba9599a7e63c?w=1200&q=85"
            alt="Fresh and delicious food"
            className="absolute inset-0 w-full h-full object-cover"
          />

          <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-black/10" />

          <div className="absolute top-8 left-8 flex items-center gap-3 text-white">
            <div className="w-11 h-11 rounded-2xl bg-orange-500 flex items-center justify-center">
              <Flame className="w-6 h-6" />
            </div>
            <span className="text-2xl font-extrabold tracking-tight">
              Twiggy<span className="text-orange-400">.</span>
            </span>
          </div>

          <div className="absolute bottom-12 left-10 right-10 text-white">
            <span className="inline-flex items-center gap-2 rounded-full bg-white/15 backdrop-blur-md px-4 py-2 text-xs font-semibold border border-white/20">
              <Sparkles className="w-4 h-4 text-orange-300" />
              YOUR AI FOOD COMPANION
            </span>

            <h2 className="text-5xl font-extrabold leading-tight mt-6">
              Cravings?
              <br />
              We've got
              <br />
              <span className="text-orange-400">your answer.</span>
            </h2>

            <p className="text-white/80 mt-5 max-w-md leading-relaxed">
              Discover delicious food, find dishes that match your preferences,
              and let Twiggy Genie help you order with confidence.
            </p>

            <div className="flex items-center gap-3 mt-8">
              <div className="flex -space-x-2">
                <div className="w-9 h-9 rounded-full bg-orange-300 border-2 border-white" />
                <div className="w-9 h-9 rounded-full bg-amber-400 border-2 border-white" />
                <div className="w-9 h-9 rounded-full bg-rose-300 border-2 border-white" />
              </div>
              <span className="text-sm text-white/80">
                Good food. Smart choices. Easy ordering.
              </span>
            </div>
          </div>
        </section>

        {/* Login form */}
        <section className="flex flex-col justify-center px-6 py-12 sm:px-12 lg:px-14">
          <div className="max-w-md w-full mx-auto">

            <div className="flex items-center gap-3 mb-10 lg:hidden">
              <div className="w-11 h-11 rounded-2xl bg-orange-500 text-white flex items-center justify-center">
                <Flame className="w-6 h-6" />
              </div>
              <span className="text-2xl font-extrabold text-stone-900">
                Twiggy<span className="text-orange-500">.</span>
              </span>
            </div>

            <div className="mb-8">
              <div className="inline-flex items-center gap-2 bg-orange-50 text-orange-700 px-3 py-1.5 rounded-full text-xs font-bold mb-5">
                <ChefHat className="w-4 h-4" />
                WELCOME BACK
              </div>

              <h1 className="text-3xl sm:text-4xl font-extrabold text-stone-900 tracking-tight">
                Sign in to Twiggy
              </h1>

              <p className="text-stone-500 text-sm mt-3 leading-relaxed">
                Your next delicious meal is just a few clicks away.
              </p>
            </div>

            {signupSuccess && (
              <div
                role="status"
                className="mb-5 text-sm text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl px-4 py-3"
              >
                Account created successfully! Please sign in with your email
                and password.
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-5">
              <div>
                <label className="block text-sm font-semibold text-stone-700 mb-2">
                  Email address
                </label>
                <input
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full px-4 py-3.5 rounded-xl border border-stone-200 bg-[#fffdf9] text-sm text-stone-900 placeholder:text-stone-400 outline-none transition focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-2">
                  <label className="block text-sm font-semibold text-stone-700">
                    Password
                  </label>
                </div>

                <input
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full px-4 py-3.5 rounded-xl border border-stone-200 bg-[#fffdf9] text-sm text-stone-900 placeholder:text-stone-400 outline-none transition focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
                />
              </div>

              {error && (
                <div
                  role="alert"
                  className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl px-4 py-3"
                >
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={busy}
                className="w-full flex items-center justify-center gap-2 py-3.5 rounded-xl bg-orange-500 hover:bg-orange-600 text-white font-bold text-sm shadow-lg shadow-orange-500/20 transition disabled:opacity-50"
              >
                {busy ? "Signing in..." : "Sign in to your account"}
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>

            <div className="flex items-center gap-3 my-7">
              <div className="h-px bg-stone-200 flex-1" />
              <span className="text-xs text-stone-400">NEW TO TWIGGY?</span>
              <div className="h-px bg-stone-200 flex-1" />
            </div>

            <Link
              href="/signup"
              className="w-full flex items-center justify-center py-3.5 rounded-xl border border-orange-200 text-orange-700 hover:bg-orange-50 font-bold text-sm transition"
            >
              Create an account
            </Link>

            <div className="flex items-center justify-center gap-2 mt-8 text-xs text-stone-400">
              <ShieldCheck className="w-4 h-4 text-emerald-600" />
              Your account and food preferences stay protected.
            </div>

            <p className="text-center text-xs text-stone-400 mt-8">
              © 2026 Twiggy Genie. Made for food lovers.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
