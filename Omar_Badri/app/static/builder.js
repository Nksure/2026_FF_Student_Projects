// Form builder: add, edit, reorder and remove questions, then send the form to the server.
(function () {
  const list = document.getElementById("questions");
  const template = document.getElementById("question-template");
  const errorsBox = document.getElementById("builder-errors");
  const createBtn = document.getElementById("create");

  function renumber() {
    list.querySelectorAll(".qcard").forEach((card, i) => {
      card.querySelector(".qnum").textContent = "Question " + (i + 1);
    });
  }

  function updateTypeFields(card) {
    const type = card.querySelector(".q-type").value;
    card.querySelector(".q-options-wrap").hidden = !(type === "single" || type === "multi");
    card.querySelector(".q-scale-wrap").hidden = type !== "scale";
  }

  function addQuestion(preset) {
    const card = template.content.firstElementChild.cloneNode(true);
    if (preset) {
      card.querySelector(".q-text").value = preset.text || "";
      card.querySelector(".q-type").value = preset.type || "single";
      card.querySelector(".q-options").value = (preset.options || []).join("\n");
    }
    card.querySelector(".q-type").addEventListener("change", () => updateTypeFields(card));
    card.addEventListener("click", (e) => {
      const act = e.target.dataset && e.target.dataset.act;
      if (!act) return;
      if (act === "remove") {
        if (list.children.length === 1) return;
        card.remove();
      } else if (act === "up" && card.previousElementSibling) {
        list.insertBefore(card, card.previousElementSibling);
      } else if (act === "down" && card.nextElementSibling) {
        list.insertBefore(card.nextElementSibling, card);
      }
      renumber();
    });
    list.appendChild(card);
    updateTypeFields(card);
    renumber();
    return card;
  }

  function collect() {
    const questions = [...list.querySelectorAll(".qcard")].map((card) => {
      const type = card.querySelector(".q-type").value;
      const q = {
        text: card.querySelector(".q-text").value.trim(),
        type: type,
        required: card.querySelector(".q-required").checked,
      };
      if (type === "single" || type === "multi") {
        q.options = card.querySelector(".q-options").value.split("\n").map((s) => s.trim()).filter(Boolean);
      }
      if (type === "scale") {
        q.scale_min = parseInt(card.querySelector(".q-min").value, 10);
        q.scale_max = parseInt(card.querySelector(".q-max").value, 10);
        q.scale_min_label = card.querySelector(".q-min-label").value.trim();
        q.scale_max_label = card.querySelector(".q-max-label").value.trim();
      }
      return q;
    });
    return {
      title: document.getElementById("title").value.trim(),
      description: document.getElementById("description").value.trim(),
      questions: questions,
    };
  }

  function checkLocally(data) {
    const problems = [];
    if (!data.title) problems.push("Please give the form a title.");
    data.questions.forEach((q, i) => {
      const n = "Question " + (i + 1) + ": ";
      if (!q.text) problems.push(n + "write the question text.");
      if ((q.type === "single" || q.type === "multi") && (q.options || []).length < 2)
        problems.push(n + "add at least 2 options, one per line.");
      if (q.type === "scale" && !(q.scale_min < q.scale_max)) problems.push(n + 'the scale "From" must be lower than "To".');
    });
    return problems;
  }

  function showErrors(problems) {
    errorsBox.replaceChildren();
    if (!problems.length) {
      errorsBox.hidden = true;
      return;
    }
    const ul = document.createElement("ul");
    problems.forEach((p) => {
      const li = document.createElement("li");
      li.textContent = p;
      ul.appendChild(li);
    });
    errorsBox.appendChild(ul);
    errorsBox.hidden = false;
    errorsBox.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  document.getElementById("add-question").addEventListener("click", () => {
    addQuestion().querySelector(".q-text").focus();
  });

  document.getElementById("builder").addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = collect();
    const problems = checkLocally(data);
    if (problems.length) return showErrors(problems);
    showErrors([]);
    createBtn.disabled = true;
    createBtn.textContent = "Creating…";
    try {
      const res = await fetch("/api/forms", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      const body = await res.json();
      if (!res.ok) {
        showErrors(body.errors || ["Could not create the form."]);
        return;
      }
      window.location.href = body.results_path + "?new=1";
    } catch (err) {
      showErrors(["Could not reach the server. Is it still running?"]);
    } finally {
      createBtn.disabled = false;
      createBtn.textContent = "Create form and get links";
    }
  });

  addQuestion();
})();
