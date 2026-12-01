// Sample data only: nothing here is real.
const tasks = [
  { title: "Reply to the design review", done: false },
  { title: "Book the team offsite", done: false },
  { title: "Pay the studio invoice", done: false },
  { title: "Water the plants", done: true },
];

const list = document.getElementById("tasks");

function render() {
  list.innerHTML = "";
  for (const task of [...tasks].sort((a, b) => a.done - b.done)) {
    const row = document.createElement("li");
    row.className = task.done ? "task done" : "task";
    row.innerHTML = '<span class="check"></span>';
    row.append(task.title);
    row.addEventListener("click", () => {
      task.done = !task.done;
      render();
    });
    list.append(row);
  }
}

document.getElementById("add").addEventListener("submit", (event) => {
  event.preventDefault();
  const field = event.target.querySelector("input");
  if (field.value.trim()) tasks.unshift({ title: field.value.trim(), done: false });
  field.value = "";
  render();
});

render();
