
"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, setStoredToken } from "@/lib/api";

export default function SignupPage() {
  const router = useRouter();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSignup(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");

    if (!name.trim() || !email.trim() || !phone.trim() || !password) {
      setError("Please fill in all four fields.");
      return;
    }

    if (!/^\S+@\S+\.\S+$/.test(email.trim())) {
      setError("Please enter a valid email address.");
      return;
    }

    if (!/^[0-9]{10}$/.test(phone.trim())) {
      setError("Enter a valid 10-digit contact number.");
      return;
    }

    if (password.length < 6) {
      setError("Password must contain at least 6 characters.");
      return;
    }

    try {
      setLoading(true);

      await api.signup({
        name: name.trim(),
        email: email.trim(),
        phone: phone.trim(),
        password,
      });

      // Signup does not automatically log the user in.
      setStoredToken(null);

      router.replace("/login?registered=1");
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create your account. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen bg-[#fffaf3] flex items-center justify-center p-4">
      <div className="w-full max-w-5xl overflow-hidden rounded-3xl bg-white shadow-2xl grid md:grid-cols-2">

        {/* Left food image section */}
        <div className="relative hidden md:block min-h-[650px]">
          <img
            src="https://images.unsplash.com/photo-1547592180-85f173990554?w=1200&q=85"
            alt="Fresh and delicious food"
            className="absolute inset-0 h-full w-full object-cover"
          />

          <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-black/10" />

          <div className="absolute bottom-10 left-10 right-10 text-white">
            <span className="inline-block rounded-full bg-orange-500 px-4 py-2 text-sm font-semibold">
              Welcome to Twiggy Genie
            </span>

            <h1 className="mt-5 text-4xl font-bold leading-tight">
              Your cravings,
              <br />
              our priority.
            </h1>

            <p className="mt-4 text-white/85">
              Discover delicious food, explore your choices, and enjoy a
              smarter way to order.
            </p>
          </div>
        </div>

        {/* Signup form */}
        <div className="flex items-center justify-center px-7 py-12 sm:px-12">
          <div className="w-full max-w-md">

            <Link href="/login" className="text-2xl font-extrabold tracking-tight text-orange-600">
              Twiggy<span className="text-stone-800"> Genie</span>
            </Link>

            <p className="mt-8 text-sm font-semibold uppercase tracking-widest text-orange-600">
              Create your account
            </p>

            <h2 className="mt-2 text-3xl font-bold text-stone-900">
              Join Twiggy!
            </h2>

            <p className="mt-2 text-sm text-stone-500">
              Sign up to start your food journey.
            </p>

            <form onSubmit={handleSignup} className="mt-8 space-y-5">

              <div>
                <label className="mb-2 block text-sm font-semibold text-stone-700">
                  Full name
                </label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Enter your full name"
                  autoComplete="name"
                  required
                  className="w-full rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 text-stone-900 outline-none transition focus:border-orange-500 focus:ring-2 focus:ring-orange-100"
                />
              </div>

              <div>
                <label className="mb-2 block text-sm font-semibold text-stone-700">
                  Email ID
                </label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  autoComplete="email"
                  required
                  className="w-full rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 text-stone-900 outline-none transition focus:border-orange-500 focus:ring-2 focus:ring-orange-100"
                />
              </div>

              <div>
                <label className="mb-2 block text-sm font-semibold text-stone-700">
                  Contact number
                </label>
                <input
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="10-digit mobile number"
                  autoComplete="tel"
                  maxLength={10}
                  inputMode="numeric"
                  required
                  className="w-full rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 text-stone-900 outline-none transition focus:border-orange-500 focus:ring-2 focus:ring-orange-100"
                />
              </div>

              <div>
                <label className="mb-2 block text-sm font-semibold text-stone-700">
                  Password
                </label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Create a password"
                  autoComplete="new-password"
                  minLength={6}
                  required
                  className="w-full rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 text-stone-900 outline-none transition focus:border-orange-500 focus:ring-2 focus:ring-orange-100"
                />
                <p className="mt-1 text-xs text-stone-400">
                  Minimum 6 characters.
                </p>
              </div>

              {error && (
                <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-xl bg-orange-500 py-3.5 font-bold text-white shadow-lg shadow-orange-200 transition hover:bg-orange-600 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading ? "Creating account..." : "Create Account"}
              </button>
            </form>

            <p className="mt-7 text-center text-sm text-stone-500">
              Already have an account?{" "}
              <Link
                href="/login"
                className="font-bold text-orange-600 hover:text-orange-700"
              >
                Sign in
              </Link>
            </p>

            <p className="mt-8 text-center text-xs text-stone-400">
              By creating an account, you agree to use Twiggy Genie responsibly.
            </p>
          </div>
        </div>
      </div>
    </main>
  );
}
