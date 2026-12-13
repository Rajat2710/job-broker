import { DatePipe, DecimalPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Observable } from 'rxjs';

import { BrokerService, Cost, Job, Loaded, Node, Sim } from './broker.service';

@Component({
  imports: [DatePipe, DecimalPipe, FormsModule],
  selector: 'app-root',
  templateUrl: './app.html',
})
export class App {
  private broker = inject(BrokerService);

  protected readonly sim = signal<Sim | null>(null);
  protected readonly queue = signal<Job[]>([]);
  protected readonly nodes = signal<Node[]>([]);
  protected readonly costs = signal<Cost[]>([]);
  protected readonly busy = signal(false);
  protected readonly error = signal('');
  protected readonly notice = signal('');
  protected readonly offline = signal(false);

  protected form = {
    team: 'vision',
    gpus: 1,
    priority: 'normal',
    estimated_minutes: 30,
    actual_minutes: null as number | null,
  };

  constructor() {
    this.refresh();
    const timer = setInterval(() => this.refresh(), 2000);
    inject(DestroyRef).onDestroy(() => clearInterval(timer));
  }

  protected totalCost() {
    return this.costs().reduce((total, row) => total + row.cost, 0);
  }

  protected totalIdle() {
    return this.costs().reduce((total, row) => total + row.idle_cost, 0);
  }

  protected advance() {
    this.act(this.broker.advance(10));
  }

  protected run() {
    this.act(this.broker.run());
  }

  protected reset() {
    this.act(this.broker.reset());
  }

  protected submit() {
    this.act(this.broker.submit(this.form), (job: Job) =>
      this.notice.set(`Submitted job ${job.id}.`),
    );
  }

  protected cancel(job: Job) {
    this.act(this.broker.cancel(job.id));
  }

  protected loadTrace() {
    this.act(this.broker.loadTrace(), (result: Loaded) =>
      this.notice.set(`Loaded ${result.loaded} jobs. Rejected: ${result.rejected.join('; ')}`),
    );
  }

  private refresh() {
    const failed = () => this.offline.set(true);
    this.broker.sim().subscribe({
      next: (sim) => {
        this.sim.set(sim);
        this.offline.set(false);
      },
      error: failed,
    });
    this.broker.queue().subscribe({ next: (jobs) => this.queue.set(jobs), error: failed });
    this.broker.nodes().subscribe({ next: (nodes) => this.nodes.set(nodes), error: failed });
    this.broker.costs().subscribe({ next: (costs) => this.costs.set(costs), error: failed });
  }

  /** Runs one button action: shows its error, then reloads the page data. */
  private act<T>(request: Observable<T>, done: (result: T) => void = () => {}) {
    this.busy.set(true);
    this.error.set('');
    this.notice.set('');
    request.subscribe({
      next: (result) => {
        this.busy.set(false);
        done(result);
        this.refresh();
      },
      error: (response: HttpErrorResponse) => {
        this.busy.set(false);
        this.error.set(`Error ${response.status}: ${JSON.stringify(response.error)}`);
      },
    });
  }
}
