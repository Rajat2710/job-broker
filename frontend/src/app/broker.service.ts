import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';

export interface Sim {
  now: string;
  policy: string;
}

export interface Job {
  id: number;
  team: string;
  gpus: number;
  priority: string;
  status: string;
  node: number | null;
  submitted_at: string;
}

export interface NewJob {
  team: string;
  gpus: number;
  priority: string;
  estimated_minutes: number;
  actual_minutes?: number | null;
}

export interface Node {
  id: number;
  node_type: string;
  team: string;
  state: string;
  gpus: number;
  used_gpus: number;
}

export interface Cost {
  team: string;
  gpu_hours: number;
  cost: number;
  busy_cost: number;
  idle_cost: number;
}

export interface Loaded {
  loaded: number;
  rejected: string[];
}

@Injectable({ providedIn: 'root' })
export class BrokerService {
  private http = inject(HttpClient);

  sim() {
    return this.http.get<Sim>('/api/sim');
  }

  queue() {
    return this.http.get<Job[]>('/api/queue');
  }

  nodes() {
    return this.http.get<Node[]>('/api/nodes');
  }

  costs() {
    return this.http.get<Cost[]>('/api/costs');
  }

  advance(minutes: number) {
    return this.http.post<Sim>('/api/sim/advance', { minutes });
  }

  run() {
    return this.http.post<Sim>('/api/sim/run', {});
  }

  reset() {
    return this.http.post<Sim>('/api/sim/reset', {});
  }

  submit(job: NewJob) {
    return this.http.post<Job>('/api/jobs', job);
  }

  cancel(id: number) {
    return this.http.post<Job>(`/api/jobs/${id}/cancel`, {});
  }

  loadTrace() {
    return this.http.post<Loaded>('/api/sim/load-trace', {});
  }
}
