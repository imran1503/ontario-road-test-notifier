import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  AlertTable,
  App,
  AuthPage,
  EmailPreview,
  History,
  HowItWorks,
  Icon,
  Overview,
  ProfileEditor,
  SelectedLocations,
  StatCard,
  api,
  dateLabel,
} from "../src/App.jsx";

const user = {
  id: 4,
  name: "Artemis",
  email: "artemis@example.test",
  bookedDate: "2030-10-20",
  locations: ["Barrie", "Orillia"],
  licenseTypes: ["G"],
  emailAlerts: true,
  emailVerified: true,
  hasSeenIntro: true,
  lastScanAt: null,
};
const notifications = [{ id: 1, date: "2030-09-22", location: "Barrie", testType: "G", emailStatus: "sent", foundAt: "2030-01-01T00:00:00Z" }];

beforeEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("shared helpers and display components", () => {
  it("formats ISO dates consistently and handles empty values", () => {
    expect(dateLabel("2030-10-20")).toBe("October 20, 2030");
    expect(dateLabel("2030-10-20", { month: "short", day: "numeric" })).toBe("Oct 20");
    expect(dateLabel("")).toBe("Not set");
  });

  it("renders an accessible decorative icon at the requested size", () => {
    const { container } = render(<Icon name="check" size={24}/>);
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(container.querySelector("svg")).toHaveAttribute("width", "24");
  });

  it("renders stat values and accent state", () => {
    render(<StatCard label="MATCHING ALERTS" value={3} foot="Saved" icon="history" accent/>);
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("MATCHING ALERTS").closest("article")).toHaveClass("stat-card-accent");
  });

  it("shows selected test centre chips or the empty state", () => {
    const { rerender } = render(<SelectedLocations locations={["Barrie", "Orillia"]}/>);
    expect(screen.getByText("Selected centres (2)")).toBeInTheDocument();
    expect(screen.getByText("Barrie")).toBeInTheDocument();
    rerender(<SelectedLocations locations={[]}/>);
    expect(screen.getByText("No centres selected")).toBeInTheDocument();
  });

  it("renders alert rows, empty state, and opens a selected alert", async () => {
    const onPreview = vi.fn();
    const { rerender } = render(<AlertTable rows={notifications} onPreview={onPreview}/>);
    expect(screen.getByRole("columnheader", { name: "FOUND DATE" })).toBeInTheDocument();
    expect(screen.getByText("Jan 1, 2030")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "TYPE" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "EMAIL" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "View alert" }));
    expect(onPreview).toHaveBeenCalledWith(notifications[0]);
    rerender(<AlertTable rows={[{ ...notifications[0], emailStatus: "recorded", foundAt: null }]} onPreview={onPreview}/>);
    expect(screen.queryByRole("columnheader", { name: "FOUND DATE" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "TYPE" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "EMAIL" })).not.toBeInTheDocument();
    expect(screen.queryByText(/Imported from saved history/)).not.toBeInTheDocument();
    expect(screen.queryByText("Saved")).not.toBeInTheDocument();
    rerender(<AlertTable rows={[]} onPreview={onPreview}/>);
    expect(screen.getByText(/No matching appointments/)).toBeInTheDocument();
  });

  it("opens and dismisses the email preview", async () => {
    const onClose = vi.fn();
    render(<EmailPreview appointment={notifications[0]} onClose={onClose} user={user}/>);
    expect(screen.getByRole("dialog")).toHaveTextContent("Barrie");
    expect(screen.getByRole("link", { name: /Book or manage on DriveTest/ })).toHaveAttribute("href", "https://booking.drivetest.ca/");
    expect(screen.getByRole("link", { name: /Book or manage on DriveTest/ })).toHaveAttribute("target", "_blank");
    await userEvent.click(screen.getByRole("button", { name: "Close alert" }));
    expect(onClose).toHaveBeenCalledOnce();
  });
});

describe("API helper", () => {
  it("sends same-origin requests and decodes successful JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ok: true }) });
    vi.stubGlobal("fetch", fetchMock);
    await expect(api("/health")).resolves.toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledWith("/api/health", expect.objectContaining({ credentials: "same-origin" }));
  });

  it("surfaces server errors and falls back for non-JSON errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, json: async () => ({ error: "Bad request" }) }));
    await expect(api("/profile")).rejects.toThrow("Bad request");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, json: async () => { throw new Error("not JSON"); } }));
    await expect(api("/profile")).rejects.toThrow("The request could not be completed.");
  });
});

describe("account form and page components", () => {
  const config = { defaults: {}, availableLocations: ["Barrie", "Orillia"], emailConfigured: false };

  it("shows registration and login choices together and switches forms", async () => {
    const user = userEvent.setup();
    render(<AuthPage config={config} onAuth={vi.fn()}/>);
    expect(screen.getByRole("button", { name: "Register" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Log in" })).toHaveAttribute("aria-pressed", "false");
    await user.click(screen.getByRole("button", { name: "Log in" }));
    expect(screen.getByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(screen.queryByLabelText("YOUR NAME")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("BOOKED TEST DATE")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Register" }));
    expect(screen.getByRole("heading", { name: "Create your account" })).toBeInTheDocument();
    expect(screen.getByLabelText("YOUR NAME")).toBeInTheDocument();
  });

  it("requests a password reset without exposing account lookup details", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ message: "If an account exists for that email, a password reset link will be sent." }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<AuthPage config={config} onAuth={vi.fn()}/>);
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    await userEvent.click(screen.getByRole("button", { name: "Reset it" }));
    await userEvent.type(screen.getByLabelText("EMAIL ADDRESS"), "driver@example.test");
    await userEvent.click(screen.getByRole("button", { name: "Send reset link" }));
    expect(await screen.findByRole("status")).toHaveTextContent("If an account exists for that email");
    expect(fetchMock).toHaveBeenCalledWith("/api/auth/password-reset/request", expect.objectContaining({ method: "POST", body: JSON.stringify({ email: "driver@example.test" }) }));
  });

  it("completes a password reset from the token in the link", async () => {
    window.history.replaceState(null, "", "/#reset-password?token=unit-test-token");
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ok: true }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<AuthPage config={config} onAuth={vi.fn()}/>);
    expect(screen.getByRole("heading", { name: "Choose a new password" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("New password"), "NewPassword8");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "NewPassword8");
    await userEvent.click(screen.getByRole("button", { name: "Reset password" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Your password has been reset.");
    expect(fetchMock).toHaveBeenCalledWith("/api/auth/password-reset/complete", expect.objectContaining({ method: "POST", body: JSON.stringify({ token: "unit-test-token", password: "NewPassword8" }) }));
    window.history.replaceState(null, "", "/");
  });

  it("filters centres and clears the test centre query", async () => {
    const user = userEvent.setup();
    render(<AuthPage config={config} onAuth={vi.fn()}/>);
    await user.type(screen.getByRole("textbox", { name: "Find a test centre" }), "barr");
    expect(screen.getByLabelText("Barrie")).toBeInTheDocument();
    expect(screen.queryByLabelText("Orillia")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Clear test centre search" }));
    expect(screen.getByLabelText("Orillia")).toBeInTheDocument();
  });

  it("submits valid signup details and rejects mismatched confirmation", async () => {
    const userEventApi = userEvent.setup();
    const onAuth = vi.fn();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => ({ user: { id: 5, name: "Test Driver" } }) }));
    render(<AuthPage config={config} onAuth={onAuth}/>);
    await userEventApi.type(screen.getByLabelText("YOUR NAME"), "Test Driver");
    await userEventApi.type(screen.getByLabelText("EMAIL ADDRESS"), "driver@example.test");
    await userEventApi.type(screen.getByLabelText("Password"), "Password8");
    await userEventApi.type(screen.getByLabelText("Confirm password"), "Different8");
    await userEventApi.type(screen.getByLabelText("BOOKED TEST DATE"), "2030-10-20");
    await userEventApi.click(screen.getByRole("checkbox", { name: "Barrie" }));
    await userEventApi.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("passwords do not match");
    expect(onAuth).not.toHaveBeenCalled();
    await userEventApi.clear(screen.getByLabelText("Confirm password"));
    await userEventApi.type(screen.getByLabelText("Confirm password"), "Password8");
    await userEventApi.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(onAuth).toHaveBeenCalledWith({ id: 5, name: "Test Driver" }));
  });

  it("renders overview actions and delegates scan, alert, and history callbacks", async () => {
    const onScan = vi.fn(); const onPreview = vi.fn(); const onHistory = vi.fn();
    render(<Overview user={user} notifications={notifications} onScan={onScan} onPreview={onPreview} onHistory={onHistory} scanning={false}/>);
    expect(screen.getByText("We’ll check your selected centres for earlier dates.")).toBeInTheDocument();
    expect(screen.getByText("Oct 20, 2030")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Book or manage on DriveTest" })).toHaveAttribute("href", "https://booking.drivetest.ca/");
    expect(screen.queryByText("Filter. Compare. Notify.")).not.toBeInTheDocument();
    expect(screen.queryByText(/Automatic email alerts ready/)).not.toBeInTheDocument();
    expect(screen.getByText("Last scan: Not scanned yet")).toBeInTheDocument();
    expect(screen.queryByText("Account active")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Check for earlier dates" }));
    await userEvent.click(screen.getByRole("button", { name: "View alert" }));
    await userEvent.click(screen.getByRole("button", { name: /View all alerts/ }));
    expect(onScan).toHaveBeenCalledOnce();
    expect(onPreview).toHaveBeenCalledWith(notifications[0]);
    expect(onHistory).toHaveBeenCalledOnce();
  });

  it("filters history by search and selected centre", async () => {
    const setFilter = vi.fn(); const setSearch = vi.fn(); const onPreview = vi.fn();
    render(<History notifications={notifications} user={user} onPreview={onPreview} filter="all" setFilter={setFilter} search="" setSearch={setSearch}/>);
    await userEvent.type(screen.getByRole("textbox", { name: "Search alert history" }), "Barrie");
    await userEvent.selectOptions(screen.getByLabelText("TEST CENTRE"), "Barrie");
    expect(setSearch).toHaveBeenCalled();
    expect(setFilter).toHaveBeenCalledWith("Barrie");
    expect(screen.getByText("Earlier appointment dates")).toBeInTheDocument();
  });

  it("saves edited booked test date through the account settings API", async () => {
    const onSave = vi.fn();
    const updatedUser = { ...user, bookedDate: "2030-10-10" };
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ profile: updatedUser }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<ProfileEditor user={user} locations={["Barrie", "Orillia"]} onSave={onSave}/>);
    expect(screen.getByRole("button", { name: "Save account settings" }).closest(".section-heading")).toBeInTheDocument();
    expect(screen.queryByText("Automatic email alerts")).not.toBeInTheDocument();
    expect(screen.queryByText("PRIVATE ACCOUNT")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("BOOKED TEST DATE"), { target: { value: "2030-10-10" } });
    await userEvent.click(screen.getByRole("button", { name: "Save account settings" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Your account settings have been saved.");
    expect(fetchMock).toHaveBeenCalledWith("/api/profile", expect.objectContaining({ method: "PUT" }));
    expect(onSave).toHaveBeenCalledWith(updatedUser);
  });

  it("saves paused email alerts and the selected automatic check frequency", async () => {
    const onSave = vi.fn();
    const updatedUser = { ...user, emailAlerts: false, scanFrequencyMinutes: 360 };
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ profile: updatedUser }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<ProfileEditor user={user} locations={["Barrie", "Orillia"]} onSave={onSave}/>);
    await userEvent.click(screen.getByRole("checkbox", { name: /Email notifications/ }));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Automatic check frequency" }), "360");
    await userEvent.click(screen.getByRole("button", { name: "Save account settings" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Your account settings have been saved.");
    const request = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(request.emailAlerts).toBe(false);
    expect(request.scanFrequencyMinutes).toBe(360);
    expect(onSave).toHaveBeenCalledWith(updatedUser);
  });

  it("offers a resend action while the account email is unverified", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ message: "A verification link was sent. Check your inbox." }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<ProfileEditor user={{ ...user, emailVerified: false }} locations={["Barrie"]} onSave={vi.fn()}/>);
    expect(screen.getByText("Verify your email to receive automatic alerts")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Resend verification email" }));
    expect(await screen.findByRole("status")).toHaveTextContent("A verification link was sent.");
    expect(fetchMock).toHaveBeenCalledWith("/api/email-verification/request", expect.objectContaining({ method: "POST" }));
  });

  it("requires matching new passwords before saving account settings", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ profile: user }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<ProfileEditor user={user} locations={["Barrie", "Orillia"]} onSave={vi.fn()}/>);
    expect(screen.getByText("Change password").closest("details")).not.toHaveAttribute("open");
    await userEvent.click(screen.getByText("Change password"));
    await userEvent.type(screen.getByLabelText("Current password"), "password");
    await userEvent.type(screen.getByLabelText("New password"), "password8");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "different8");
    await userEvent.click(screen.getByRole("button", { name: "Save account settings" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("new passwords do not match");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("explains how a profile's date and test filters affect scans", () => {
    render(<HowItWorks user={user}/>);
    expect(screen.getByText(/Barrie or Orillia/)).toBeInTheDocument();
    expect(screen.getByText(/October 20, 2030/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Three steps" })).toBeInTheDocument();
    expect(screen.queryByText("Verify your email to receive automatic alerts")).not.toBeInTheDocument();
  });

  it("lets an unverified user resend a verification email from the main banner", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ message: "A verification link was sent. Check your inbox." }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<HowItWorks user={{ ...user, emailVerified: false }}/>);
    expect(screen.getByText("Verify your email to receive automatic alerts")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Resend verification email" }));
    expect(await screen.findByRole("status")).toHaveTextContent("A verification link was sent.");
    expect(fetchMock).toHaveBeenCalledWith("/api/email-verification/request", expect.objectContaining({ method: "POST" }));
  });

  it("shows loading and connection errors in the root app", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("API unavailable")));
    render(<App/>);
    expect(screen.getByText(/Connecting to Road Test Alert/)).toBeInTheDocument();
    expect(await screen.findByText("API unavailable")).toBeInTheDocument();
  });

  it("keeps the email warning hidden when email delivery is configured", async () => {
    const responses = {
      "/api/config": { defaults: {}, availableLocations: ["Barrie"], emailConfigured: true },
      "/api/me": { user },
      "/api/notifications": { notifications: [] },
      "/api/email-status": { configured: true },
    };
    vi.stubGlobal("fetch", vi.fn((url) => Promise.resolve({ ok: true, json: async () => responses[url] })));
    const { container } = render(<App/>);
    expect(await screen.findByRole("heading", { name: /Welcome back, Artemis/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View source on GitHub" })).toHaveAttribute("href", "https://github.com/imran1503/ontario-road-test-notifier");
    expect(screen.queryByText("Email setup needed")).not.toBeInTheDocument();
    expect(container.querySelector(".topbar-account")).not.toHaveClass("has-email-warning");
  });

  it("lands new accounts on How it works and records the first visit", async () => {
    const newUser = { ...user, hasSeenIntro: false };
    const responses = {
      "/api/config": { defaults: {}, availableLocations: ["Barrie"], emailConfigured: true },
      "/api/me": { user: newUser },
      "/api/onboarding/complete": { user: { ...newUser, hasSeenIntro: true } },
      "/api/notifications": { notifications: [] },
      "/api/email-status": { configured: true },
    };
    const fetchMock = vi.fn((url) => Promise.resolve({ ok: true, json: async () => responses[url] }));
    vi.stubGlobal("fetch", fetchMock);
    render(<App/>);
    expect(await screen.findByRole("heading", { name: "How the alerts work" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Three steps" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith("/api/onboarding/complete", expect.objectContaining({ method: "POST" }));
  });
});
