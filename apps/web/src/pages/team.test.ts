import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError } from "../api/client.ts";
import { acceptError, inviteLink, loginError, memberError, roleLabel } from "./team.ts";

const t = (s: string) => s;

test("login errors never say which credential was wrong", () => {
  assert.equal(loginError(new ApiError(401, "invalid_credentials", "x"), t), "Wrong name or password.");
  assert.match(loginError(new ApiError(429, "too_many_attempts", "x"), t), /Too many sign-in attempts/);
  assert.equal(loginError(new ApiError(0, "network", "API down"), t), "The server is not reachable. Tell your administrator.");
});

test("invite errors map 404, 409 and 422", () => {
  assert.match(acceptError(new ApiError(404, "invite_not_found", "x"), t), /not valid/);
  assert.match(acceptError(new ApiError(409, "name_taken", "x"), t), /already taken/);
  assert.equal(acceptError(new ApiError(422, "weak_password", "Password too short"), t), "Password too short");
});

test("last-owner conflict gets its own message", () => {
  assert.match(memberError(new ApiError(409, "last_owner", "x"), t), /at least one owner/);
  assert.match(memberError(new ApiError(403, "forbidden", "x"), t), /does not allow/);
  assert.equal(memberError(new Error("boom"), t), "boom");
});

test("invite link escapes the code and uses the given origin", () => {
  assert.equal(inviteLink("a/b c", "https://axiom.example"), "https://axiom.example/invite/a%2Fb%20c");
  assert.equal(roleLabel("owner", t), "Owner");
});
