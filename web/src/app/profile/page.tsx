
"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  Copy,
  Check,
  Save,
  ShieldCheck,
  KeyRound,
  Camera,
  UserRound,
  Trash2,
  Upload,
  UtensilsCrossed,
} from "lucide-react";
import { API_BASE, api, getStoredToken } from "@/lib/api";
import type { Diet, User } from "@/lib/types";

const CITIES = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune",
];

const ALLERGENS = [
  "dairy",
  "egg",
  "gluten",
  "peanut",
  "shellfish",
  "soy",
  "tree_nut",
];

const DIETS: { value: Diet; label: string }[] = [
  { value: "veg", label: "Vegetarian" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "jain", label: "Jain" },
  { value: "nonveg", label: "Non-Veg" },
];

export default function ProfilePage() {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [user, setUser] = useState<User | null>(null);
  const [name, setName] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<Diet>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState(500);

  const [avatar, setAvatar] = useState("");
  const [avatarError, setAvatarError] = useState("");

  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState("");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const token = getStoredToken();

    if (!token) {
      router.replace("/login");
      return;
    }

    api
      .getProfile()
      .then((u) => {
        setUser(u);
        setName(u.name);
        setCity(u.profile.city);
        setAddress(u.profile.address);
        setDiet(u.profile.diet);
        setAllergens(u.profile.allergens);
        setBudget(u.profile.budget);

        // Load this user's saved photo from this browser.
        const savedAvatar = localStorage.getItem(
          `twiggy_avatar_${u.id}`
        );

        if (savedAvatar) {
          setAvatar(savedAvatar);
        }
      })
      .catch(() => router.replace("/login"));
  }, [router]);

  const handleAvatarUpload = (
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = e.target.files?.[0];

    if (!file || !user) return;

    setAvatarError("");

    if (!file.type.startsWith("image/")) {
      setAvatarError("Please select an image file.");
      e.target.value = "";
      return;
    }

    // Keep the image small enough for browser storage.
    if (file.size > 1 * 1024 * 1024) {
      setAvatarError("Please select an image smaller than 1 MB.");
      e.target.value = "";
      return;
    }

    const reader = new FileReader();

    reader.onload = () => {
      const image = reader.result as string;

      try {
        localStorage.setItem(
          `twiggy_avatar_${user.id}`,
          image
        );

        setAvatar(image);
        setAvatarError("");
      } catch {
        setAvatarError(
          "Unable to save this image. Please choose a smaller photo."
        );
      }
    };

    reader.onerror = () => {
      setAvatarError("Unable to read this image.");
    };

    reader.readAsDataURL(file);

    // Allow selecting the same file again.
    e.target.value = "";
  };

  const removeAvatar = () => {
    if (!user) return;

    localStorage.removeItem(`twiggy_avatar_${user.id}`);
    setAvatar("");
    setAvatarError("");
  };

  const toggleAllergen = (a: string) => {
    setAllergens((prev) =>
      prev.includes(a)
        ? prev.filter((x) => x !== a)
        : [...prev, a]
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();

    setSaving(true);
    setSavedMsg("");
    setError("");

    try {
      const updated = await api.updateProfile({
        name,
        city,
        address,
        diet,
        allergens,
        budget,
      });

      setUser(updated);

      setSavedMsg(
        "Profile saved! Your safety preferences have been updated."
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to save profile."
      );
    } finally {
      setSaving(false);
    }
  };

  const handleCopyToken = async () => {
    const tok = getStoredToken();

    if (!tok) return;

    try {
      await navigator.clipboard.writeText(tok);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Unable to copy token. Please try again.");
    }
  };

  if (!user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#fffaf3] text-stone-500 text-sm">
        Loading profile...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#fffaf3] py-8 px-4">
      <div className="max-w-3xl mx-auto space-y-6">

        {/* Header */}
        <div className="flex items-center justify-between">
          <Link
            href="/"
            className="inline-flex items-center gap-2 text-sm font-semibold text-stone-600 hover:text-orange-600 transition"
          >
            <ArrowLeft className="w-4 h-4" />
            Back to Genie
          </Link>

          <span className="text-xs text-stone-400 font-mono">
            ID: {user.id}
          </span>
        </div>

        {/* Profile photo section */}
        <div className="bg-white border border-orange-100 rounded-3xl p-6 sm:p-8 shadow-sm">
          <div className="flex flex-col sm:flex-row items-center gap-6">

            <div className="relative">
              <div className="w-32 h-32 rounded-full overflow-hidden border-4 border-orange-100 bg-orange-50 flex items-center justify-center shadow-sm">
                {avatar ? (
                  <img
                    src={avatar}
                    alt="Profile photo"
                    className="w-full h-full object-cover"
                  />
                ) : (
                  <div className="w-full h-full flex flex-col items-center justify-center bg-gradient-to-br from-orange-100 to-amber-200">
                    <UtensilsCrossed className="w-10 h-10 text-orange-600" />
                    <span className="text-[10px] font-bold text-orange-700 mt-1">
                      TWIGGY
                    </span>
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="absolute bottom-1 right-1 w-10 h-10 rounded-full bg-orange-500 hover:bg-orange-600 text-white flex items-center justify-center border-4 border-white shadow transition"
                aria-label="Upload profile photo"
              >
                <Camera className="w-4 h-4" />
              </button>
            </div>

            <div className="text-center sm:text-left flex-1">
              <p className="text-xs font-bold uppercase tracking-widest text-orange-500 mb-2">
                Your Twiggy Profile
              </p>

              <h1 className="text-2xl font-extrabold text-stone-900">
                {name || "Welcome to Twiggy!"}
              </h1>

              <p className="text-sm text-stone-500 mt-1">
                Manage your account, food preferences and safety settings.
              </p>

              <div className="flex flex-wrap justify-center sm:justify-start gap-2 mt-4">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-orange-500 hover:bg-orange-600 text-white text-xs font-semibold transition"
                >
                  <Upload className="w-4 h-4" />
                  {avatar ? "Change Photo" : "Upload Photo"}
                </button>

                {avatar && (
                  <button
                    type="button"
                    onClick={removeAvatar}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-xl border border-red-200 text-red-600 hover:bg-red-50 text-xs font-semibold transition"
                  >
                    <Trash2 className="w-4 h-4" />
                    Remove Photo
                  </button>
                )}
              </div>

              <p className="text-[11px] text-stone-400 mt-3">
                JPG, PNG or other image formats. Maximum size: 1 MB.
              </p>

              {avatarError && (
                <p className="text-xs text-red-600 mt-2">
                  {avatarError}
                </p>
              )}
            </div>
          </div>

          <input
            ref={fileInputRef}
            type="file"
            accept="image/*"
            onChange={handleAvatarUpload}
            className="hidden"
          />
        </div>

        {/* Profile form */}
        <form
          onSubmit={handleSave}
          className="bg-white border border-orange-100 rounded-3xl p-6 sm:p-8 shadow-sm space-y-6"
        >
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-orange-100 flex items-center justify-center">
              <ShieldCheck className="w-5 h-5 text-orange-600" />
            </div>

            <div>
              <h2 className="text-lg font-bold text-stone-900">
                Profile & Safety Preferences
              </h2>
              <p className="text-xs text-stone-500">
                Personalize your food ordering experience.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-stone-700 mb-2">
                Full Name
              </label>

              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="w-full px-4 py-3 rounded-xl border border-stone-200 text-sm outline-none focus:border-orange-400 focus:ring-2 focus:ring-orange-100"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-stone-700 mb-2">
                City
              </label>

              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="w-full px-4 py-3 rounded-xl border border-stone-200 text-sm bg-white outline-none focus:border-orange-400"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-stone-700 mb-2">
                Delivery Address
              </label>

              <input
                type="text"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                className="w-full px-4 py-3 rounded-xl border border-stone-200 text-sm outline-none focus:border-orange-400"
                placeholder="Enter your delivery address"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-stone-700 mb-2">
                Default Budget (₹)
              </label>

              <input
                type="number"
                min={50}
                max={20000}
                value={budget}
                onChange={(e) => setBudget(Number(e.target.value))}
                className="w-full px-4 py-3 rounded-xl border border-stone-200 text-sm outline-none focus:border-orange-400"
              />
            </div>
          </div>

          {/* Diet */}
          <div>
            <label className="block text-xs font-semibold text-stone-700 mb-3">
              Food Preference
            </label>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {DIETS.map((d) => (
                <button
                  key={d.value}
                  type="button"
                  onClick={() => setDiet(d.value)}
                  className={`py-3 px-3 rounded-xl border text-xs font-semibold transition ${
                    diet === d.value
                      ? "border-orange-400 bg-orange-50 text-orange-700"
                      : "border-stone-200 hover:border-orange-200 text-stone-600"
                  }`}
                >
                  {d.label}
                </button>
              ))}
            </div>
          </div>

          {/* Allergens */}
          <div>
            <label className="block text-xs font-semibold text-stone-700 mb-3">
              Food Allergies & Allergens
            </label>

            <div className="flex flex-wrap gap-2">
              {ALLERGENS.map((a) => {
                const active = allergens.includes(a);

                return (
                  <button
                    key={a}
                    type="button"
                    onClick={() => toggleAllergen(a)}
                    className={`px-4 py-2 rounded-full text-xs font-semibold border transition ${
                      active
                        ? "bg-red-50 border-red-300 text-red-700"
                        : "bg-white border-stone-200 text-stone-600 hover:border-orange-300"
                    }`}
                  >
                    {active ? "✓ " : ""}
                    {a.replace("_", " ")}
                  </button>
                );
              })}
            </div>

            <p className="text-[11px] text-stone-400 mt-2">
              Selected allergens will be used by Twiggy's food safety preferences.
            </p>
          </div>

          {savedMsg && (
            <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl px-4 py-3">
              {savedMsg}
            </div>
          )}

          {error && (
            <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-xl px-4 py-3">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center justify-center gap-2 px-6 py-3 rounded-xl bg-orange-500 hover:bg-orange-600 text-white font-bold text-sm transition disabled:opacity-50"
          >
            <Save className="w-4 h-4" />
            {saving ? "Saving..." : "Save Changes"}
          </button>
        </form>

        {/* MCP connection */}
        <div className="bg-white border border-orange-100 rounded-3xl p-6 sm:p-8 shadow-sm space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-stone-100 flex items-center justify-center">
              <KeyRound className="w-5 h-5 text-stone-600" />
            </div>

            <div>
              <h2 className="font-bold text-stone-900">
                Connect External MCP Client
              </h2>
              <p className="text-xs text-stone-500">
                Connect Twiggy with your external AI tools.
              </p>
            </div>
          </div>

          <p className="text-xs text-stone-500 leading-relaxed">
            Use this endpoint and your personal Bearer token in MCP Inspector,
            Claude Desktop, or Cursor.
          </p>

          <div className="bg-stone-50 border border-stone-200 rounded-xl p-4 font-mono text-xs text-stone-700 break-all">
            Endpoint: {API_BASE}/mcp
          </div>

          <button
            type="button"
            onClick={handleCopyToken}
            className="inline-flex items-center gap-2 px-4 py-3 rounded-xl border border-stone-200 hover:bg-orange-50 hover:border-orange-200 text-xs font-semibold text-stone-700 transition"
          >
            {copied ? (
              <>
                <Check className="w-4 h-4 text-emerald-600" />
                Token copied!
              </>
            ) : (
              <>
                <Copy className="w-4 h-4" />
                Copy Bearer Token
              </>
            )}
          </button>
        </div>

        <p className="text-center text-[11px] text-stone-400 pb-4">
          Made with care by Twiggy Genie
        </p>
      </div>
    </div>
  );
}
