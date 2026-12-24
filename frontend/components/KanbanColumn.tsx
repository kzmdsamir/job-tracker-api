"use client";
import { ReactNode, useState } from "react";
import type { Status } from "../lib/api";
import { STAGE_LABEL } from "../lib/utils";
import { Icon, icons } from "./ui";

export default function KanbanColumn({ status, count, onAdd, onDropApp, children }: {
  status: Status; count: number; onAdd: (s: Status) => void;
  onDropApp: (appId: number, s: Status) => void; children: ReactNode;
}) {
  const [over, setOver] = useState(false);
  return (
    <div className={`column ${over ? "dropOver" : ""}`} data-status={status}
      onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = "move"; setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault(); setOver(false);
        const id = Number(e.dataTransfer.getData("text/plain"));
        if (id) onDropApp(id, status);
      }}>
      <header className="colHead">
        <span className={`dot st-${status}`} aria-hidden="true" />
        <b>{STAGE_LABEL[status]}</b>
        <span className="colCount mono">{count}</span>
        <button type="button" className="iconBtn small colAdd" aria-label={`Add job to ${STAGE_LABEL[status]}`} onClick={() => onAdd(status)}>
          <Icon d={icons.plus} size={14} />
        </button>
      </header>
      <div className="columnBody">
        {count === 0
          ? <button type="button" className="emptyCol" onClick={() => onAdd(status)}>Drop here or + Add</button>
          : children}
      </div>
    </div>
  );
}
