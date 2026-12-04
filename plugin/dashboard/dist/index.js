/* The Vidur tab on Hermes' configuration page. Plain JavaScript, no build step: React and the page's own components
   come from window.__HERMES_PLUGIN_SDK__. Every call goes to Vidur's small API at /api/plugins/vidur/ (plugin_api.py).
   Five parts: Setup, Connections, You, Posts, Persona. Nothing here publishes: posting stays with /post on Telegram. */
(function () {
  "use strict";

  var SDK = window.__HERMES_PLUGIN_SDK__;
  if (!SDK || !window.__HERMES_PLUGINS__) return;
  var React = SDK.React;
  var h = React.createElement;
  var useState = SDK.hooks.useState;
  var useEffect = SDK.hooks.useEffect;
  var useCallback = SDK.hooks.useCallback;
  var useRef = SDK.hooks.useRef;
  var C = SDK.components;
  var BASE = "/api/plugins/vidur";

  var PARTS = [
    ["setup", "Setup"],
    ["connections", "Connections"],
    ["you", "You"],
    ["posts", "Posts"],
    ["persona", "Persona"]
  ];

  function call(path, body) {
    var init = body === undefined ? undefined : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    };
    return SDK.fetchJSON(BASE + path, init);
  }

  function errorText(e) {
    return (e && (e.message || String(e))) || "Something went wrong.";
  }

  /* One region that loads data: loading (shown after 300 ms), error with Retry, or the data. */
  function useData(path) {
    var st = useState({ state: "loading", data: null, error: "" });
    var value = st[0], set = st[1];
    var load = useCallback(function () {
      set(function (old) { return { state: "loading", data: old.data, error: "" }; });
      call(path).then(function (d) {
        if (d && d.ok === false && d.error) set({ state: "error", data: null, error: d.error });
        else set({ state: "full", data: d, error: "" });
      }).catch(function (e) {
        set(function (old) { return { state: "error", data: old.data, error: errorText(e) }; });
      });
    }, [path]);
    useEffect(load, [load]);
    return [value, load];
  }

  function Later(props) {
    var st = useState(false);
    useEffect(function () {
      var t = setTimeout(function () { st[1](true); }, 300);
      return function () { clearTimeout(t); };
    }, []);
    return st[0] ? h("p", { className: "vd-muted", role: "status" }, props.children) : null;
  }

  function Region(props) {
    var v = props.value;
    if (v.state === "error") {
      return h("div", { className: "vd-problem", role: "alert" },
        h("p", null, "Could not load this part: " + v.error),
        h(C.Button, { size: "sm", outlined: true, onClick: props.retry }, "Retry"));
    }
    if (!v.data) return h("div", { "aria-busy": "true" }, h(Later, null, "Loading…"));
    return props.children(v.data);
  }

  /* --- small pieces ------------------------------------------------------------------------------------------- */

  var MARKS = {
    ok: h("svg", { viewBox: "0 0 16 16", "aria-hidden": "true", className: "vd-mark" },
      h("path", { d: "M3.5 8.5l3 3 6-7", fill: "none", stroke: "currentColor", strokeWidth: "1.8",
        strokeLinecap: "round", strokeLinejoin: "round" })),
    todo: h("svg", { viewBox: "0 0 16 16", "aria-hidden": "true", className: "vd-mark" },
      h("circle", { cx: "8", cy: "8", r: "5.5", fill: "none", stroke: "currentColor", strokeWidth: "1.6" })),
    problem: h("svg", { viewBox: "0 0 16 16", "aria-hidden": "true", className: "vd-mark" },
      h("path", { d: "M8 2.5l6 11H2z", fill: "none", stroke: "currentColor", strokeWidth: "1.6",
        strokeLinejoin: "round" }),
      h("path", { d: "M8 6.5v3.2M8 11.6v.1", stroke: "currentColor", strokeWidth: "1.6", strokeLinecap: "round" }))
  };
  var WORDS = { ok: "Ready", todo: "To do", problem: "Problem" };

  function State(props) {
    var s = props.state || "todo";
    return h("span", { className: "vd-state vd-state-" + s }, MARKS[s], h("span", null, props.word || WORDS[s]));
  }

  function Section(props) {
    return h("section", { className: "vd-section", "aria-labelledby": props.id },
      h("div", { className: "vd-section-head" },
        h("h2", { id: props.id, className: "vd-h2" }, props.title),
        props.end || null),
      props.intro ? h("p", { className: "vd-intro" }, props.intro) : null,
      props.children);
  }

  function Facts(props) {
    return h("dl", { className: "vd-facts" }, props.rows.filter(function (r) { return r[1] !== null && r[1] !== undefined; })
      .map(function (r) {
        return h("div", { key: r[0], className: "vd-fact" }, h("dt", null, r[0]), h("dd", null, r[1] === "" ? "—" : r[1]));
      }));
  }

  function Table(props) {
    return h("div", { className: "vd-table-wrap", role: "region", "aria-label": props.label, tabIndex: 0 },
      h("table", { className: "vd-table" },
        h("caption", { className: "vd-hidden" }, props.label),
        h("thead", null, h("tr", null, props.head.map(function (x) {
          return h("th", { key: x, scope: "col" }, x);
        }))),
        h("tbody", null, props.rows)));
  }

  function Empty(props) {
    return h("p", { className: "vd-empty" }, props.children);
  }

  function Status(props) {
    if (!props.text) return h("p", { className: "vd-status", role: "status" });
    return h("p", { className: "vd-status" + (props.bad ? " vd-status-bad" : ""), role: "status" }, props.text);
  }

  /* --- Setup -------------------------------------------------------------------------------------------------- */

  function Setup() {
    var r = useData("/setup");
    var t = useState(null), tests = t[0], setTests = t[1];
    var b = useState(false), busy = b[0], setBusy = b[1];
    function runTests() {
      setBusy(true);
      call("/setup/test", {}).then(function (d) {
        var byId = {};
        (d.tests || []).forEach(function (x) { byId[x.id] = x; });
        setTests(d.ok === false ? { _error: d.error } : byId);
      }).catch(function (e) { setTests({ _error: errorText(e) }); })
        .then(function () { setBusy(false); });
    }
    return h(Region, { value: r[0], retry: r[1] }, function (d) {
      return h("div", { className: "vd-stack" },
        h(Section, {
          id: "vd-checklist", title: d.done + " of " + d.total + " ready",
          intro: "What Vidur needs, and what is still missing. Live tests make one small call each "
            + "(Telegram, the free AI, one YouTube point, LinkedIn); nothing is sent or posted.",
          end: h("div", { className: "vd-actions" },
            h(C.Button, { size: "sm", outlined: true, onClick: r[1] }, "Check again"),
            h(C.Button, { size: "sm", onClick: runTests, disabled: busy }, busy ? "Testing…" : "Run live tests"))
        },
          tests && tests._error ? h(Status, { text: "The live tests could not run: " + tests._error, bad: true }) : null,
          h("ul", { className: "vd-checks" }, d.checks.map(function (c) {
            var live = tests && tests[c.id];
            return h("li", { key: c.id, className: "vd-check" },
              h(State, { state: c.state }),
              h("div", { className: "vd-check-body" },
                h("p", { className: "vd-check-name" }, c.name),
                h("p", { className: "vd-check-note" }, c.note),
                c.how ? h("p", { className: "vd-check-how" }, c.how) : null,
                live ? h("p", { className: "vd-check-live" },
                  h(State, { state: live.state, word: live.state === "ok" ? "Test passed" : "Test failed" }),
                  " ", live.note) : null));
          }))),
        h(Section, { id: "vd-jobs", title: "Timed jobs", intro: "Vidur's jobs in Hermes' timetable (times in your time zone)." },
          d.jobs.length ? h(Table, {
            label: "Vidur's timed jobs", head: ["Job", "When (cron)", "On", "Last run", "Next run", "Last result"],
            rows: d.jobs.map(function (j) {
              return h("tr", { key: j.name },
                h("td", null, h("code", null, j.name)), h("td", null, h("code", null, j.when)),
                h("td", null, j.on ? "On" : "Off"), h("td", null, j.last_at || "—"), h("td", null, j.next_at || "—"),
                h("td", null, j.last === "" ? "—" : j.last === "ok" ? "OK" :
                  h("span", { title: j.error }, h(State, { state: "problem", word: j.last }))));
            })
          }) : h(Empty, null, "None of Vidur's timed jobs were found. They are made once, during the install.")),
        h("p", { className: "vd-foot" }, "Vidur " + d.version + " · data folder " + d.home));
    });
  }

  /* --- Connections -------------------------------------------------------------------------------------------- */

  function LinkedIn(props) {
    var li = props.li;
    var s1 = useState(null), started = s1[0], setStarted = s1[1];
    var s2 = useState(""), address = s2[0], setAddress = s2[1];
    var s3 = useState({ text: "", bad: false }), msg = s3[0], setMsg = s3[1];
    var s4 = useState(false), confirming = s4[0], setConfirming = s4[1];
    var s5 = useState(false), busy = s5[0], setBusy = s5[1];

    function start() {
      setMsg({ text: "", bad: false });
      call("/linkedin/start", {}).then(function (d) {
        if (d.ok) setStarted(d); else setMsg({ text: d.error, bad: true });
      }).catch(function (e) { setMsg({ text: errorText(e), bad: true }); });
    }
    function finish(ev) {
      ev.preventDefault();
      setBusy(true);
      call("/linkedin/finish", { address: address }).then(function (d) {
        if (d.ok) {
          setMsg({ text: "Signed in as " + (d.name || "you") + ". The pass lasts " + d.days + " days.", bad: false });
          setStarted(null); setAddress(""); props.reload();
        } else setMsg({ text: d.error, bad: true });
      }).catch(function (e) { setMsg({ text: errorText(e), bad: true }); })
        .then(function () { setBusy(false); });
    }
    function signOut() {
      call("/linkedin/remove", {}).then(function () {
        setConfirming(false); setMsg({ text: "Signed out. The pass is deleted on the server.", bad: false });
        props.reload();
      }).catch(function (e) { setConfirming(false); setMsg({ text: errorText(e), bad: true }); });
    }

    var state = !li.connected ? "todo" : li.ran_out ? "problem" : li.days_left <= 10 ? "todo" : "ok";
    var word = !li.connected ? "Not connected" : li.ran_out ? "Pass ran out" : "Connected";
    return h(Section, {
      id: "vd-linkedin", title: "LinkedIn",
      intro: "Vidur writes LinkedIn drafts; a post goes out only when you send /post on Telegram. "
        + "LinkedIn gives personal apps a 60-day pass, so you sign in again about every two months."
    },
      h("div", { className: "vd-row" },
        h(State, { state: state, word: word }),
        li.connected ? h("span", { className: "vd-muted" },
          (li.name ? li.name + " · " : "") + (li.ran_out ? "ran out " + li.until : li.days_left + " days left, until " + li.until))
          : null),
      !li.app ? h("p", { className: "vd-check-how" },
        "First add your LinkedIn app's LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET on Hermes' Keys page.") : null,
      li.app && !started ? h("div", { className: "vd-actions" },
        h(C.Button, { size: "sm", onClick: start }, li.connected ? "Sign in again" : "Sign in to LinkedIn"),
        li.connected ? h(C.Button, { size: "sm", outlined: true, destructive: true, onClick: function () { setConfirming(true); } },
          "Sign out") : null) : null,
      started ? h("ol", { className: "vd-steps" },
        h("li", null,
          h("p", null, "Open LinkedIn's page, log in as yourself and press Allow."),
          h("a", { className: "vd-link-button", href: started.url, target: "_blank", rel: "noopener noreferrer" },
            "Open LinkedIn's page")),
        h("li", null,
          h("p", null, "The browser then lands on " + started.redirect + " and shows an error page. That is expected."),
          h("form", { className: "vd-paste", onSubmit: finish },
            h("label", { htmlFor: "vd-li-address" }, "Paste the whole address from the browser's bar"),
            h("div", { className: "vd-paste-row" },
              h(C.Input, {
                id: "vd-li-address", value: address, autoComplete: "off", spellCheck: false,
                placeholder: started.redirect + "?code=…",
                onChange: function (e) { setAddress(e.target.value); }
              }),
              h(C.Button, { size: "sm", type: "submit", disabled: busy || !address.trim() }, busy ? "Signing in…" : "Finish sign-in"),
              h(C.Button, { size: "sm", ghost: true, type: "button", onClick: function () { setStarted(null); } }, "Cancel")),
            h("p", { className: "vd-check-how" }, "The address works once, within " + started.minutes + " minutes.")))) : null,
      h(Status, msg),
      h(C.ConfirmDialog, {
        open: confirming, title: "Sign out of LinkedIn?", destructive: true, confirmLabel: "Sign out",
        description: "The pass is deleted on the server. Drafts stay; you can sign in again any time.",
        onCancel: function () { setConfirming(false); }, onConfirm: signOut
      }));
  }

  function Connections() {
    var r = useData("/connections");
    return h(Region, { value: r[0], retry: r[1] }, function (d) {
      if (d.problem) return h("div", { className: "vd-problem", role: "alert" }, h("p", null, d.problem));
      return h("div", { className: "vd-stack" },
        h(LinkedIn, { li: d.linkedin, reload: r[1] }),
        h(Section, {
          id: "vd-youtube", title: "YouTube (read-only)",
          intro: "Your own channels' numbers: watch time, sources, audience. Vidur can only read them. "
            + "Connecting needs a browser on the same computer: python -m vidur connect youtube."
        },
          d.youtube.length ? h(Table, {
            label: "YouTube connections", head: ["Channel", "State", "Since", "Numbers up to"],
            rows: d.youtube.map(function (c) {
              return h("tr", { key: c.name }, h("td", null, c.name),
                h("td", null, h(State, { state: c.connected ? "ok" : "todo", word: c.connected ? "Connected" : "Not connected" })),
                h("td", null, c.since || "—"), h("td", null, c.newest_day || "—"));
            })
          }) : h(Empty, null, "No channel of yours in the settings yet. Add one under You → Settings file.")),
        h(Section, {
          id: "vd-instagram", title: "Instagram",
          intro: "Followers and reach for each channel's Instagram account, read once a day. An auto-DM sends only when you switch it on with /autodm NAME on. Connect with scripts/connect-instagram.sh."
        },
          d.instagram.length ? h(Table, {
            label: "Instagram connections", head: ["Channel", "Account", "Since", "Last read"],
            rows: d.instagram.map(function (c) {
              return h("tr", { key: c.name }, h("td", null, c.name),
                h("td", null, c.connected ? "@" + c.username : h(State, { state: "todo", word: "Not connected" })),
                h("td", null, c.since || "—"), h("td", null, c.read || "—"));
            })
          }) : h(Empty, null, "No channel of yours in the settings yet.")),
        h(Section, { id: "vd-telegram-channel", title: "Telegram channel" },
          h("p", { className: "vd-check-note" }, d.telegram_channel
            ? "/post sends a Telegram draft to " + d.telegram_channel + "."
            : "No channel set. Add publish.telegram_channel under You → Settings file.")));
    });
  }

  /* --- an editor for a whole file (the settings file, the persona) --------------------------------------------- */

  function Editor(props) {
    var s1 = useState(props.text), text = s1[0], setText = s1[1];
    var s2 = useState({ text: "", bad: false, lines: null }), msg = s2[0], setMsg = s2[1];
    var s3 = useState(false), busy = s3[0], setBusy = s3[1];
    var saved = useRef(props.text);
    var dirty = text !== saved.current;

    useEffect(function () {
      props.onDirty(dirty);
      return function () { props.onDirty(false); };
    }, [dirty]);

    function send(save) {
      setBusy(true);
      props.send(text, save).then(function (d) {
        if (d.ok === false) setMsg({ text: d.error || (save ? "Not saved. Fix these first:" : "Problems found:"), bad: true, lines: d.problems || null });
        else {
          if (d.saved || save) saved.current = text;
          setMsg({ text: (d.summary || d.note || "Done.") + (d.backup ? " The old one is kept as " + d.backup + "." : ""),
            bad: false, lines: null });
        }
      }).catch(function (e) { setMsg({ text: errorText(e), bad: true, lines: null }); })
        .then(function () { setBusy(false); });
    }

    return h("div", { className: "vd-editor-wrap" },
      h("label", { htmlFor: props.id, className: "vd-hidden" }, props.label),
      h("textarea", {
        id: props.id, className: "vd-editor", value: text, spellCheck: false, rows: props.rows || 24,
        onChange: function (e) { setText(e.target.value); }
      }),
      h("div", { className: "vd-actions" },
        props.check ? h(C.Button, { size: "sm", outlined: true, disabled: busy, onClick: function () { send(false); } }, "Check") : null,
        h(C.Button, { size: "sm", disabled: busy || !dirty, onClick: function () { send(true); } }, busy ? "Saving…" : "Save"),
        dirty ? h(C.Button, {
          size: "sm", ghost: true, disabled: busy,
          onClick: function () { setText(saved.current); setMsg({ text: "", bad: false, lines: null }); }
        }, "Undo changes") : null,
        h("span", { className: "vd-muted" }, dirty ? "Not saved yet" : "")),
      h(Status, { text: msg.text, bad: msg.bad }),
      msg.lines ? h("ul", { className: "vd-problems" }, msg.lines.map(function (l, i) { return h("li", { key: i }, l); })) : null);
  }

  /* --- You ---------------------------------------------------------------------------------------------------- */

  function You(props) {
    var r = useData("/you");
    var f = useData("/settings-file");
    return h("div", { className: "vd-stack" },
      h(Region, { value: r[0], retry: r[1] }, function (d) {
        if (d.problem) {
          return h("div", { className: "vd-problem", role: "alert" },
            h("p", null, "The settings file has problems, so this summary can't be shown. Fix it below."),
            h("pre", { className: "vd-pre" }, d.problem));
        }
        return h("div", { className: "vd-stack" },
          h(Section, { id: "vd-about", title: "About you" },
            h(Facts, {
              rows: [["Vidur calls you", d.call_me], ["Language", d.language], ["Time zone", d.timezone],
                ["Sleep (no messages)", d.sleep], ["Morning brief", d.brief], ["Name on LinkedIn", d.linkedin_name]]
            })),
          h(Section, { id: "vd-goals", title: "Goals", intro: "This week's goals change by message: /goals, /target." },
            d.big_goals.length ? h("ul", { className: "vd-list" }, d.big_goals.map(function (g, i) { return h("li", { key: i }, g); })) : null,
            d.week_goals.length ? h(Table, {
              label: "This week's goals", head: ["This week", "Set by"],
              rows: d.week_goals.map(function (g, i) {
                return h("tr", { key: i }, h("td", null, g.text), h("td", null, g.default ? "Vidur (default)" : "You"));
              })
            }) : h(Empty, null, "No goals for this week.")),
          h(Section, { id: "vd-channels", title: "Your channels" },
            d.channels.length ? h(Table, {
              label: "Your channels", head: ["Channel", "Niche", "Leans to", "Channels followed", "Note"],
              rows: d.channels.map(function (c) {
                return h("tr", { key: c.name }, h("td", null, c.name), h("td", null, c.niche || "—"), h("td", null, c.lean || "—"),
                  h("td", { className: "vd-num" }, c.watching), h("td", null, c.note || "—"));
              })
            }) : h(Empty, null, "No channel yet. Add your channels in the settings file below.")),
          h(Section, { id: "vd-watches", title: "Watches", intro: "The scout's daily lists. Change them by message: /watches." },
            h(Table, {
              label: "Watches", head: ["Watch", "Time", "On", "Made by"],
              rows: d.watches.map(function (w) {
                return h("tr", { key: w.name + w.time }, h("td", null, w.name), h("td", null, w.time),
                  h("td", null, w.on ? "On" : "Off"), h("td", null, w.own ? "Vidur" : "You"));
              })
            })),
          h(Section, {
            id: "vd-cards", title: "Cards",
            intro: "What Vidur knows about you and your voice, used in every script pack and LinkedIn draft."
          },
            d.cards.length ? h(Table, {
              label: "Cards", head: ["Card", "Size", "Changed"],
              rows: d.cards.map(function (c) {
                return h("tr", { key: c.name }, h("td", null, h("code", null, c.name)),
                  h("td", { className: "vd-num" }, c.size.toLocaleString("en-IN") + " characters"), h("td", null, c.changed));
              })
            }) : h(Empty, null, "No cards yet.")));
      }),
      h(Region, { value: f[0], retry: f[1] }, function (d) {
        return h(Section, {
          id: "vd-settings-file", title: "Settings file",
          intro: "Everything about you in one file (" + d.name + "). Check reads it the way Vidur does; Save checks it "
            + "first, keeps the old file as a backup, and Vidur uses the new one from his next message."
        },
          h(Editor, {
            id: "vd-settings-text", label: "Settings file", text: d.text, rows: 28, check: true, onDirty: props.onDirty,
            send: function (text, save) { return call("/settings-file", { text: text, save: save }); }
          }));
      }));
  }

  /* --- Posts -------------------------------------------------------------------------------------------------- */

  var GROUPS = [
    ["waiting", "Waiting for you", "No drafts are waiting. Ask for one on Telegram: /linkedin."],
    ["timed", "Going out at a set time", "Nothing is timed. /post N 5pm sets a time."],
    ["posted", "Posted", "Nothing posted yet."],
    ["skipped", "Skipped", "Nothing skipped."]
  ];

  function Draft(props) {
    var p = props.p;
    var first = (p.text.split("\n")[0] || "").slice(0, 110);
    var when = props.group === "timed" ? "goes out " + p.goes_out : props.group === "posted" ? "posted " + p.posted : "made " + p.made;
    var results = p.results ? Object.keys(p.results).map(function (k) {
      var v = p.results[k];
      return k + " " + (typeof v === "number" ? v.toLocaleString("en-IN") : v);
    }).join(" · ") : "";
    return h("li", { className: "vd-draft" },
      h("details", null,
        h("summary", null,
          h("span", { className: "vd-draft-id" }, "#" + p.id),
          h("span", { className: "vd-draft-first" }, first),
          h("span", { className: "vd-draft-meta" }, p.place + " · " + when)),
        h("div", { className: "vd-draft-body" },
          h("pre", { className: "vd-pre" }, p.text),
          h(Facts, {
            rows: [["Written by", p.by], ["From", p.source || null], ["Picture", p.picture ? "Yes" : "No"],
              ["Results", results || null], ["Link", p.link ? h("a", { href: p.link, target: "_blank", rel: "noopener noreferrer" }, p.link) : null],
              ["Last try", p.error || null]]
          }))));
  }

  function Posts() {
    var r = useData("/posts");
    return h(Region, { value: r[0], retry: r[1] }, function (d) {
      return h("div", { className: "vd-stack" },
        h("p", { className: "vd-note" },
          "Only you publish, with /post N on Telegram (/post N 5pm for a time). This page shows the queue; it can't post."),
        GROUPS.map(function (g) {
          var list = d[g[0]] || [];
          return h(Section, {
            key: g[0], id: "vd-posts-" + g[0], title: g[1] + " (" + list.length + ")",
            end: g[0] === "waiting" ? h(C.Button, { size: "sm", outlined: true, onClick: r[1] }, "Refresh") : null
          },
            list.length ? h("ul", { className: "vd-drafts" }, list.map(function (p) { return h(Draft, { key: p.id, p: p, group: g[0] }); }))
              : h(Empty, null, g[2]));
        }));
    });
  }

  /* --- Persona ------------------------------------------------------------------------------------------------ */

  function Persona(props) {
    var r = useData("/persona");
    return h(Region, { value: r[0], retry: r[1] }, function (d) {
      return h(Section, {
        id: "vd-persona", title: "Persona",
        intro: "Who Vidur is and how he talks: his name, what he calls you, his tone and his rules. Saving keeps the old "
          + "text as a backup and tells every open chat to use the new one from its next message."
      },
        h(Facts, {
          rows: [["Last changed", d.changed || "never"], ["Backups kept", String(d.backups)],
            ["Changed on this page", d.from_tab ? "Yes. Vidur's deploy script keeps it and does not overwrite it." : null]]
        }),
        h(Editor, {
          id: "vd-persona-text", label: "Persona", text: d.text, rows: 30, check: false, onDirty: props.onDirty,
          send: function (text) { return call("/persona", { text: text }); }
        }));
    });
  }

  /* --- the tab ------------------------------------------------------------------------------------------------ */

  function partFromUrl() {
    var x = new URLSearchParams(window.location.search).get("part");
    return PARTS.some(function (p) { return p[0] === x; }) ? x : "setup";
  }

  var LEAVE = "You have changes that are not saved. Leave them?";

  function VidurTab() {
    var s = useState(partFromUrl()), part = s[0], setPart = s[1];
    var dirty = useRef(false);
    var refs = useRef({});

    useEffect(function () {
      function warn(e) { if (dirty.current) { e.preventDefault(); e.returnValue = LEAVE; return LEAVE; } }
      window.addEventListener("beforeunload", warn);
      return function () { window.removeEventListener("beforeunload", warn); };
    }, []);

    function go(next, focus) {
      if (next === part) return;
      if (dirty.current && !window.confirm(LEAVE)) return;
      dirty.current = false;
      var url = new URL(window.location.href);
      url.searchParams.set("part", next);
      window.history.replaceState(window.history.state, "", url.toString());
      setPart(next);
      if (focus && refs.current[next]) refs.current[next].focus();
    }

    function keys(e) {
      var i = PARTS.findIndex(function (p) { return p[0] === part; });
      var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? PARTS.length - 1 : null;
      if (j === null) return;
      e.preventDefault();
      go(PARTS[(j + PARTS.length) % PARTS.length][0], true);
    }

    var onDirty = useCallback(function (v) { dirty.current = v; }, []);
    var body = part === "setup" ? h(Setup) : part === "connections" ? h(Connections) : part === "you" ? h(You, { onDirty: onDirty })
      : part === "posts" ? h(Posts) : h(Persona, { onDirty: onDirty });

    return h("div", { className: "vd-tab" },
      h("div", { className: "vd-parts", role: "tablist", "aria-label": "Vidur", onKeyDown: keys },
        PARTS.map(function (p) {
          var on = p[0] === part;
          return h("button", {
            key: p[0], id: "vd-part-" + p[0], role: "tab", type: "button", className: "vd-part",
            "aria-selected": on ? "true" : "false", "aria-controls": "vd-panel", tabIndex: on ? 0 : -1,
            ref: function (el) { refs.current[p[0]] = el; },
            onClick: function () { go(p[0], false); }
          }, p[1]);
        })),
      h("div", { id: "vd-panel", role: "tabpanel", "aria-labelledby": "vd-part-" + part, className: "vd-panel" }, body));
  }

  window.__HERMES_PLUGINS__.register("vidur", VidurTab);
})();
