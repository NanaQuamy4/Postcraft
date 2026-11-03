import type { SettingGroup } from "../api";
import type { IconName } from "../components/Icon";

export const GROUPS: Record<SettingGroup, { title: string; icon: IconName; intro: string }> = {
  brand: {
    title: "Brand profile", icon: "palette",
    intro: "How Postcraft writes about you. These details go into every caption.",
  },
  ai: {
    title: "AI providers", icon: "key",
    intro: "Postcraft reads your designs with AI and tries each provider in turn, so one working key is enough. Only change the model names if a provider retires one. The Test button tells you when that happens.",
  },
  meta: {
    title: "Facebook & Instagram", icon: "link",
    intro: "Needed to post. Instagram posts go through your Facebook Page, so connect the Page first.",
  },
  telegram: {
    title: "Telegram alerts", icon: "bell",
    intro: "Optional. Get a message on your phone when posts are ready to review.",
  },
  engine: {
    title: "Folder & grouping", icon: "folder",
    intro: "How designs are picked up and grouped into carousels.",
  },
};

export const isGroup = (value: string | undefined): value is SettingGroup => !!value && value in GROUPS;
