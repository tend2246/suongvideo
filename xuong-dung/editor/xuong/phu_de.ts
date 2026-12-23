import { useEditorWorkspaceStore } from "../stores/editor-workspace-store";
import { useProjectStore } from "../stores/project-store";
import { getLinkedCaptions } from "../utils/linked-caption-edit";

/** Các khối được chọn cùng phụ đề gắn với chúng. Nút mắt xích đang tắt thì giữ nguyên lựa chọn. */
export function kemPhuDe(ids: readonly string[]): string[] {
  const store = useProjectStore.getState();
  if (!useEditorWorkspaceStore.getState().linkedSelection) return [...ids];
  const phuDe = ids.flatMap((id) => {
    const clip = store.getClip(id);
    return clip ? getLinkedCaptions(store, clip).map((c) => c.id) : [];
  });
  return [...new Set([...ids, ...phuDe])];
}
