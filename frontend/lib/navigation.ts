import {
  Activity, Bell, BookOpen, Box, CircleDollarSign, Container, Database, GitBranch, KeyRound,
  LayoutDashboard, Rocket, Settings, ShieldCheck, Sparkles, Terminal, Users, Workflow,
} from "lucide-react";

export const navigation = [
  { title: "Workspace", items: [
    { key: "overview", label: "Overview", icon: LayoutDashboard },
    { key: "projects", label: "Projects", icon: Box },
    { key: "deployments", label: "Deployments", icon: Rocket },
    { key: "pipelines", label: "Pipelines", icon: Workflow },
  ] },
  { title: "Infrastructure", items: [
    { key: "containers", label: "Containers", icon: Container },
    { key: "kubernetes", label: "Kubernetes", icon: GitBranch },
    { key: "monitoring", label: "Monitoring", icon: Activity },
    { key: "logs", label: "Logs", icon: Terminal },
    { key: "environment", label: "Environment Variables", icon: KeyRound },
    { key: "databases", label: "Databases", icon: Database },
  ] },
  { title: "Operations", items: [
    { key: "assistant", label: "AI Assistant", icon: Sparkles },
    { key: "costs", label: "Cost Analytics", icon: CircleDollarSign },
    { key: "security", label: "Security", icon: ShieldCheck },
    { key: "teams", label: "Teams", icon: Users },
    { key: "notifications", label: "Notifications", icon: Bell },
  ] },
  { title: "Resources", items: [
    { key: "documentation", label: "Documentation", icon: BookOpen },
    { key: "settings", label: "Settings", icon: Settings },
  ] },
];

export const pages = navigation.flatMap(group => group.items);
