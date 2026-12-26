import { Link } from "react-router";
import { useFiles } from "../api/queries";
import { Loaded } from "../ui/Loaded";
import { ScreenTitle } from "../ui/ScreenTitle";
import { Section } from "../ui/Section";
import ui from "../ui/ui.module.css";
import { AddFiles } from "./AddFiles";
import { useColumnContext } from "./ColumnLayout";
import { FileList } from "./FileList";

export function Import() {
  const column = useColumnContext();
  const files = useFiles(column.id);
  return (
    <>
      <ScreenTitle
        title="Import"
        intro="Upload exports from the plant. The app keeps every original file unchanged until you delete it."
      />
      <Loaded query={files} what="the files">
        {(list) => (
          <>
            <AddFiles column={column} files={list} />
            <Section
              title="Files"
              actions={column.setup.files_imported > 0 && <Link className="button" to="../tags">Continue to tags</Link>}
            >
              {list.length === 0 ? (
                <p className={ui.empty}>
                  No files yet. Start with historian data and laboratory results. The steam analysis needs both.
                </p>
              ) : (
                <FileList column={column} files={list} />
              )}
            </Section>
          </>
        )}
      </Loaded>
    </>
  );
}
