// Scripted sample review of Level 1. In the real app Gemini produces the readings and replies.
// `ink` is drawn on the sheet: text at [x, y] in plan feet, and arrows as lists of points.
// `box` is the close-up area: [x0, y0, x1, y1].

const move = (feet) => [{ action: "move", id: "L1-PWD-E", dx: feet, dy: 0 }];

export const SPECS = [
  {
    id: "S1", title: "Rename the kitchen", elements: ["105"], confidence: 0.97,
    text: "KITCHEN / BREAKFAST",
    note: "The existing room name is struck through.",
    steps: [{ action: "set_parameter", id: "105", parameter: "Name", value: "Kitchen / Breakfast" }],
    ink: { text: [[21.6, 34.2, "KITCHEN /"], [21.6, 32.6, "BREAKFAST"]], arrows: [[[21.3, 33.6], [17, 34.6], [13.2, 33.4]]], strike: [[7.4, 33.35], [12.6, 33.55]] },
    box: [5, 28, 31, 38],
    chat: [{ ask: "Does this rename anything else?", reply: "No. Only the Name of room 105 changes. Its number, area and boundary stay as they are." }],
  },
  {
    id: "S2", title: "Widen the rear slider", elements: ["D102"], confidence: 0.94,
    text: "8'-0\" SLIDER",
    note: null,
    steps: [{ action: "change_type", id: "D102", width: 8 }],
    ink: { text: [[21.6, 41.2, "8'-0\" SLIDER"]], arrows: [[[21.3, 41.4], [18.6, 42.2], [15.4, 40.6]]] },
    box: [7, 35.5, 31.5, 44],
    chat: [{ ask: "Will 8'-0\" fit in that wall?", reply: "Yes. The door stays centered where it is, so it grows 1'-0\" on each side. That leaves more than 2'-0\" to the party wall and 2'-6\" to window W103." }],
  },
  {
    id: "S3", title: "Remove the kitchen window", elements: ["W103"], confidence: 0.92,
    text: "NO WINDOW, UPPER CABINETS HERE",
    note: "The cabinets aren't in this model, so only the window is removed.",
    steps: [{ action: "delete", id: "W103" }],
    ink: { text: [[-9.6, 36.6, "NO WINDOW,"], [-9.6, 35, "UPPER CABS"], [-9.6, 33.4, "HERE"]], arrows: [[[-3.2, 37.4], [-0.6, 38.6], [3.2, 38.9]]], cross: [3.5, 38.7, 6.5, 40.6] },
    box: [-10, 32.4, 9, 41.5],
    chat: [{ ask: "What happens to the wall?", reply: "The opening closes and wall L1-REAR becomes solid there. Nothing else is hosted in that part of the wall." }],
  },
  {
    id: "S4", title: "Enlarge the powder room", elements: ["L1-PWD-E"], confidence: 0.95,
    text: "MOVE WALL 3'-0\"",
    note: "The dimension is written up against the wall.",
    steps: move(3),
    ink: { text: [[10.2, 22.3, "MOVE WALL"], [9.4, 14.1, "1'-6\""]], arrows: [[[9.6, 18.2], [11, 18.15], [12.4, 18.2]]] },
    box: [3, 12.4, 20.5, 24.2],
    chat: [
      {
        ask: "Re-read the dimension in the close-up.",
        reply: "I misread it. The first digit is a 1 that touches the wall line, and the inches are a 6. The note says 1'-6\", not 3'-0\". I propose moving the wall 1'-6\" instead.",
        revision: { text: "MOVE WALL 1'-6\"", note: "Corrected after a second look at the close-up.", confidence: 0.98, steps: move(1.5) },
      },
      { ask: "What else moves with the wall?", reply: "Door D103 is hosted in it, so it moves too. The two powder room walls that join it get longer. The dining room gets smaller by the same area." },
    ],
  },
  {
    id: "S5", title: "Add a wall between living and dining", elements: ["L1-NEW-1"], confidence: 0.9,
    text: "NEW WALL 5'-0\"",
    note: "Drawn as a line from the right party wall.",
    steps: [{ action: "create_wall", id: "L1-NEW-1", level: "L1", type: "INT", start: [14.33333, 13.8125], end: [19.33333, 13.8125] }],
    ink: { text: [[21.6, 11.2, "NEW WALL"], [21.6, 9.6, "5'-0\""]], arrows: [[[21.3, 11.6], [19.4, 11.8], [17.2, 13.3]]], line: [[14.33, 13.8], [19.3, 13.85]] },
    box: [11, 8, 31, 17],
    chat: [{ ask: "Which wall type are you using?", reply: "The 2x4 partition used for every other interior wall on this level. The note doesn't name a type." }],
  },
  {
    id: "S6", title: "Pocket door at the powder room", elements: ["D103"], confidence: 0.95, manual: true,
    text: "CAN THIS BE A POCKET DOOR?",
    note: "A question, and no pocket door family is loaded.",
    proposal: "By hand: load a single pocket door family, then swap door D103 (2'-4\" wide) for it.",
    steps: [],
    ink: { text: [[21.6, 19.8, "CAN THIS BE A"], [21.6, 18.2, "POCKET DOOR?"]], arrows: [[[21.3, 19], [15, 16.2], [9.7, 16.4]]] },
    box: [6, 13, 31, 22],
    chat: [{ ask: "Why can't this go to Revit?", reply: "The tool only sends a fixed set of edits that it can check. Loading a door family isn't one of them, so this stays a manual item with exact instructions." }],
  },
];
