import Link from "next/link";
import { ArrowUpRight, BookOpen, Box, GitBranch, KeyRound, Rocket, Terminal } from "lucide-react";
import { apiUrl } from "@/lib/api";
import { PageTitle } from "./overview";

const guides = [
  { id: "demo", title: "Getting started", icon: BookOpen, text: "Open the demo workspace and create a project. The initial projects, pipelines, cluster inventory, and metrics are seeded examples. Demo changes persist in the local SQLite database and are scoped to this browser’s demo identity.", action: "Open projects", href: "/workspace/projects" },
  { id: "api", title: "API documentation", icon: Terminal, text: "Inspect the REST contract in OpenAPI. Protected endpoints require a verified Supabase access token in production. Workspace paths include the team ID.", action: "Open API reference", href: apiUrl + "/docs" },
  { id: "deploy", title: "Deployment guide", icon: Rocket, text: "Choose a project and environment, then review its deployment record and logs. Simulation is available locally. A live Render deployment requires a server-side binding and an authorized workspace administrator.", action: "Open deployments", href: "/workspace/deployments" },
  { id: "docker", title: "Docker guide", icon: Box, text: "Generate a Dockerfile or Compose starter from Containers. Review the build context and runtime entry point before building an image. Real container actions require a loopback agent and an explicit container allowlist.", action: "Open containers", href: "/workspace/containers" },
  { id: "kubernetes", title: "Kubernetes guide", icon: GitBranch, text: "Filter inventory by namespace resources, deployments, pods, or services. Use the YAML viewer to inspect the observed demo fields. Repository manifests provision the platform application separately.", action: "Open Kubernetes", href: "/workspace/kubernetes" },
  { id: "variables", title: "Environment variables", icon: KeyRound, text: "Store values against a project and environment. Values are encrypted and masked after saving. Publish values separately in the authorized provider when deploying a real application.", action: "Open environment variables", href: "/workspace/environment" },
  { id: "troubleshooting", title: "Troubleshooting", icon: Terminal, text: "Start with the failing deployment’s logs. Check the lockfile, runtime version, project branch, and provider health. Use the assistant for a topic-specific troubleshooting checklist.", action: "Open AI Assistant", href: "/workspace/assistant" },
];

export function Documentation() {
  return <><PageTitle title="Documentation" description="Guides for getting started, deploying projects, and troubleshooting the platform." />
    <div className="documentation-grid">{guides.map(({ id, title, icon: Icon, text, action, href }) => <section id={id} className="panel doc-card" key={id}>
      <span className="metric-icon tone-blue"><Icon size={18} /></span><h2>{title}</h2><p>{text}</p>
      {href.startsWith("/") ? <Link className="text-link" href={href}>{action} <ArrowUpRight size={14} /></Link> :
        <a className="text-link" href={href} target="_blank" rel="noreferrer">{action} <ArrowUpRight size={14} /></a>}
    </section>)}</div></>;
}
