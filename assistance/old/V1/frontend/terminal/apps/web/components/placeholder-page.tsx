import React from "react";
import { Sparkles, Construction } from "lucide-react";

export function PlaceholderPage({ title, description }: { title: string, description: string }) {
  return (
    <div className="flex flex-col items-center justify-center h-full p-8 text-center space-y-4">
      <div className="h-20 w-20 bg-muted/30 rounded-full flex items-center justify-center border border-border shadow-inner relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-tr from-primary/20 to-transparent opacity-50" />
        <Construction className="h-10 w-10 text-muted-foreground animate-pulse" />
      </div>
      <h1 className="text-3xl font-bold tracking-tight bg-clip-text text-transparent bg-gradient-to-r from-foreground to-muted-foreground">
        {title}
      </h1>
      <p className="text-muted-foreground max-w-md">
        {description}
      </p>
      
      <div className="mt-8 p-4 bg-primary/10 border border-primary/20 rounded-lg flex items-center gap-3">
        <Sparkles className="h-5 w-5 text-primary" />
        <span className="text-sm font-medium text-primary">Coming soon in the next update</span>
      </div>
    </div>
  );
}
